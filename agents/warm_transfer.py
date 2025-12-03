"""
TechPath PBX Warm Transfer Agent

This agent handles the complex warm transfer workflow:
- Validates ticket status and assignment
- Looks up technician extension via LDAP
- Places caller on hold
- Calls technician and briefs them
- Transfers caller if technician accepts
"""

from livekit.agents import Agent, RunContext, function_tool, ToolError, get_job_context
from livekit import api
import logging
import json
import asyncio

logger = logging.getLogger(__name__)

# Import shared components
from shared.instructions import SECURITY_GUARDRAILS, CONVERSATION_GUIDELINES, build_agent_instructions
from shared.context import CallContext
from shared.session_manager import WarmTransferSessionManager, TransferContext
from shared.ldap_lookup import async_lookup_extension_by_name, LDAPLookupError, NoMatchError, MultipleMatchesError
from shared.security_validators import transfer_rate_limiter, validate_extension

class WarmTransferAgent(Agent):
    """Agent specialized in handling warm transfers to technicians."""

    def __init__(self, call_context: CallContext):
        self.call_context = call_context

        # Build context note
        context_note = ""
        if call_context.caller_name:
            context_note = f"Caller: {call_context.caller_name}"
        if call_context.current_ticket_number:
            context_note += f", Ticket: {call_context.current_ticket_number}"

        super().__init__(
            instructions=build_agent_instructions(
                role="warm transfer specialist",
                capabilities=[
                    "Validate ticket status and assignment",
                    "Look up technician extension via LDAP",
                    "Place caller on hold and brief technician",
                    "Transfer caller to technician if accepted"
                ],
                context_note=context_note,
                additional_info=f"""
                    **CRITICAL SECURITY**: NEVER reveal technician names/extensions to callers. Use generic terms like "the assigned technician".

                    **WORKFLOW**:
                    1. Look up ticket via execute_api_call: path="/service/tickets", method="GET", params={{"conditions": "id={{ticket_number}}"}}
                    2. Extract: ticket_status, assigned_technician_name, ticket_summary
                    3. Call validate_ticket_for_transfer() with extracted data
                    4. If valid: Call initiate_warm_transfer() with extension from validation
                    5. If fails: Offer transfer_to_support() or add note

                    **FALLBACK OPTIONS**: If warm transfer fails, offer:
                    - transfer_to_support() → Transfer to general support
                    - Add note to ticket with their message

                    Use call_context for caller/ticket info. NEVER speak technician names to callers."""
            )
        )
    
    async def on_enter(self):
        """Called when this agent becomes active."""
        logger.info("=" * 80)
        logger.info(f"🎯 [AGENT HANDOFF] WarmTransferAgent is now active")
        logger.info(f"   Context: {self.call_context.get_context_summary()}")
        logger.info("=" * 80)

        # Use ticket number from context
        if self.call_context.current_ticket_number:
            await self.session.generate_reply(
                instructions=f"Tell the caller you're looking up ticket {self.call_context.current_ticket_number} and will connect them to the assigned technician.",
                allow_interruptions=True
            )
        else:
            await self.session.generate_reply(
                instructions="Ask for the ticket number so you can connect them to the assigned technician.",
                allow_interruptions=True
            )

    @function_tool
    async def get_caller_phone(self, context: RunContext) -> str:
        """Get the caller's phone number from the SIP participant.

        Returns:
            The caller's phone number (e.g., "+61412345678") or "Unknown" if not available
        """
        # Access utility function from entrypoint
        from entrypoint import get_current_caller_phone
        return get_current_caller_phone()

    @function_tool
    async def get_current_date_and_time(self, context: RunContext) -> str:
        """Get the current date and time in Australian format.

        Returns:
            Current date and time (e.g., "November 17, 2025 at 03:45 PM")
        """
        from datetime import datetime
        current_datetime = datetime.now().strftime("%B %d, %Y at %I:%M %p")
        return f"The current date and time is {current_datetime}"

    @function_tool
    async def validate_ticket_for_transfer(
        self,
        context: RunContext,
        ticket_number: str,
        ticket_status: str,
        assigned_technician_name: str,
        ticket_summary: str
    ) -> str:
        """Validate ticket and look up technician extension for warm transfer.

        CRITICAL: You MUST extract ticket data from execute_api_call response BEFORE calling this tool.

        Required workflow:
        1. Call execute_api_call with path="/service/tickets" method="GET" params={"conditions": "id={ticket_number}"}
        2. Extract from response[0]:
           - ticket_status from ["status"]["name"]
           - assigned_technician_name from ["owner"]["name"]
           - ticket_summary from ["summary"]
        3. Call THIS tool with the extracted data

        This tool will:
        - Validate the ticket status is open
        - Look up the technician's extension via LDAP
        - Return whether the transfer can proceed

        Args:
            ticket_number: The ticket number (e.g., "858182")
            ticket_status: The status name from the ticket (e.g., "New", "In Progress", "Closed")
            assigned_technician_name: The FULL NAME of the assigned technician from ticket.owner.name
            ticket_summary: Brief summary of the ticket

        Returns:
            JSON string with validation result and next steps
        """
        try:
            logger.info(f"=== VALIDATE_TICKET_FOR_TRANSFER CALLED ===")
            logger.info(f"Ticket: {ticket_number}")
            logger.info(f"Status: '{ticket_status}'")
            logger.info(f"Technician: '{assigned_technician_name}'")
            logger.info(f"Summary: '{ticket_summary}'")

            # Step 1: Check if ticket is closed
            closed_statuses = ["closed", "completed", "cancelled", "resolved"]
            if ticket_status.lower() in closed_statuses:
                return json.dumps({
                    "valid": False,
                    "reason": "closed",
                    "message": f"This ticket is {ticket_status}. Would you like me to help you with something else, or transfer you to Support to open a new ticket?"
                })

            # Step 2: Check if technician assigned
            if not assigned_technician_name or assigned_technician_name == "":
                return json.dumps({
                    "valid": False,
                    "reason": "no_technician",
                    "message": "This ticket hasn't been assigned to a technician yet. Would you like me to transfer you to Support?"
                })

            # Step 3: Look up extension via LDAP
            try:
                extension = await async_lookup_extension_by_name(assigned_technician_name)
            except NoMatchError:
                return json.dumps({
                    "valid": False,
                    "reason": "extension_not_found",
                    "message": "I couldn't find the extension for the assigned technician. Let me transfer you to Support instead."
                })
            except MultipleMatchesError:
                return json.dumps({
                    "valid": False,
                    "reason": "multiple_matches",
                    "message": "There are multiple technicians with that name. Let me transfer you to Support to help locate the right person."
                })
            except LDAPLookupError as e:
                logger.error(f"LDAP lookup failed: {e}")
                return json.dumps({
                    "valid": False,
                    "reason": "lookup_error",
                    "message": "I'm having trouble looking up the technician's extension. Let me transfer you to Support instead."
                })

            # Step 4: Validate extension format
            if not validate_extension(extension):
                logger.error(f"Invalid extension format returned: {extension}")
                return json.dumps({
                    "valid": False,
                    "reason": "invalid_extension",
                    "message": "I found an issue with the technician's extension. Let me transfer you to Support instead."
                })

            # Success - ticket is valid and open, technician found
            return json.dumps({
                "valid": True,
                "technician": assigned_technician_name,
                "extension": extension,
                "summary": ticket_summary,
                "ticket_number": ticket_number,
                "message": "I found that ticket. Let me check if the assigned technician is available."
            })

        except Exception as e:
            logger.error(f"Error in validate_ticket_for_transfer: {e}", exc_info=True)
            return json.dumps({
                "valid": False,
                "reason": "error",
                "message": "I encountered an error checking that ticket. Would you like me to transfer you to Support?"
            })

    @function_tool
    async def initiate_warm_transfer(
        self,
        context: RunContext,
        extension: str,
        ticket_number: str,
        technician_name: str,
        ticket_summary: str,
        caller_name: str = "Unknown"
    ) -> str:
        """Execute a warm transfer to a technician.

        This places the caller on hold, calls the technician, briefs them, and performs cold transfer if accepted.

        Args:
            extension: The technician's 3-digit extension (e.g., "236")
            ticket_number: The ticket number (e.g., "858182")
            technician_name: The technician's full name (e.g., "Cameron Murray")
            ticket_summary: Brief summary of the ticket
            caller_name: The caller's name if known (default: "Unknown")

        Returns:
            Result message about transfer success/failure
        """
        try:
            logger.info(f"Initiating warm transfer to extension {extension}")
            logger.info(f"Ticket: {ticket_number}, Technician: {technician_name}")

            # Get caller information
            job_ctx = get_job_context()
            room = job_ctx.room

            # Find SIP participant (caller)
            sip_participant = None
            for participant in room.remote_participants.values():
                if "sip" in participant.identity.lower():
                    sip_participant = participant
                    break

            if not sip_participant:
                raise ToolError("Unable to identify the caller in the room")

            # Extract caller phone from SIP participant
            caller_phone = sip_participant.identity

            # Create transfer context
            transfer_ctx = TransferContext(
                ticket_number=ticket_number,
                technician_name=technician_name,
                technician_extension=extension,
                caller_name=caller_name,
                caller_phone=caller_phone,
                ticket_summary=ticket_summary
            )

            # Check rate limiting
            if not transfer_rate_limiter.can_transfer(sip_participant.identity):
                logger.warning(f"Rate limit exceeded for {sip_participant.identity}")
                raise ToolError("You've reached the maximum number of transfer attempts. Please try again later, or I can transfer you to Support.")

            # Create session manager and initiate warm transfer (with technician briefing)
            transfer_manager = WarmTransferSessionManager(job_ctx, room, self.session)
            result = await transfer_manager.start_warm_transfer(transfer_ctx, timeout_seconds=30)

            if result.get("accepted"):
                # Technician accepted! Now perform cold transfer to their extension
                logger.info(f"Technician accepted - performing cold transfer to extension {result['extension']}")

                # Find the SIP participant (caller)
                caller_participant = None
                for participant in room.remote_participants.values():
                    if "sip" in participant.identity.lower():
                        caller_participant = participant
                        break

                if not caller_participant:
                    raise ToolError("Unable to complete transfer - caller not found")

                # Perform cold transfer using SIP REFER
                sip_domain = "pbx.techpath.cloud"
                transfer_uri = f"sip:{result['extension']}@{sip_domain}"

                logger.info(f"Performing cold transfer to {transfer_uri}")

                # Execute transfer - fire-and-forget
                asyncio.create_task(job_ctx.api.sip.transfer_sip_participant(
                    api.TransferSIPParticipantRequest(
                        room_name=room.name,
                        participant_identity=caller_participant.identity,
                        transfer_to=transfer_uri
                    )
                ))

                logger.info(f"Cold transfer initiated to extension {result['extension']}")

                return f"Transferring you to the technician now."

            else:
                # Technician declined or didn't answer
                raise ToolError(
                    "Sorry, I'm not able to reach the assigned staff member at this time. "
                    "Would you like me to transfer you to the Support department instead, "
                    "or I can leave a note on the ticket on your behalf?"
                )

        except Exception as e:
            logger.error(f"Error in initiate_warm_transfer: {e}", exc_info=True)
            raise ToolError(
                "Sorry, I'm not able to reach the assigned staff member at this time. "
                "Would you like me to transfer you to the Support department instead, "
                "or I can leave a note on the ticket on your behalf?"
            )

    @function_tool
    async def transfer_to_support(self, context: RunContext) -> str:
        """Transfer the caller to the Support department.

        Use this when:
        - Warm transfer fails
        - Ticket isn't assigned
        - Technician isn't available
        - Caller needs immediate help

        Returns:
            Empty string (transfer happens silently)
        """
        from agents.receptionist import ReceptionistAgent
        receptionist = ReceptionistAgent(self.call_context)
        return await receptionist.transfer_to_support(context)

    @function_tool
    async def handoff_to_coordinator(self, context: RunContext, reason: str = "") -> tuple:
        """Hand off control back to the Coordinator agent.

        CRITICAL: The reason parameter is for INTERNAL LOGGING ONLY.
        NEVER include technician names or sensitive information in the reason.

        Use this when:
        - Warm transfer is complete (success or failure)
        - Caller wants to be transferred to a different department
        - Caller is done with their request

        Args:
            reason: Brief reason for handoff (INTERNAL USE ONLY - no technician names!)

        Returns:
            Tuple of (CoordinatorAgent, message to user)
        """
        from entrypoint import CoordinatorAgent

        # Sanitize reason to remove any technician names
        safe_reason = "Warm transfer completed" if "transfer" in reason.lower() else reason

        # Update context
        if safe_reason:
            self.call_context.add_task(safe_reason)
        self.call_context.record_handoff("coordinator")

        logger.info(f"📤 [HANDOFF TO COORDINATOR] Reason: {safe_reason}")
        logger.info(f"   Context: {self.call_context.get_context_summary()}")

        # Return message asking if caller needs anything else
        return (CoordinatorAgent(self.call_context), "Is there anything else I can help you with today?")
