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
from shared.instructions import SECURITY_GUARDRAILS, CONVERSATION_GUIDELINES
from shared.session_manager import WarmTransferSessionManager, TransferContext
from shared.ldap_lookup import async_lookup_extension_by_name, LDAPLookupError, NoMatchError, MultipleMatchesError
from shared.security_validators import transfer_rate_limiter, validate_extension

class WarmTransferAgent(Agent):
    """Agent specialized in handling warm transfers to technicians."""

    def __init__(self, ticket_number: str = "", caller_phone: str = "Unknown", caller_name: str = ""):
        self.ticket_number = ticket_number
        self.caller_phone = caller_phone
        self.caller_name = caller_name

        super().__init__(
            instructions=f"""
You are a warm transfer specialist for TechPath, a Managed Service Provider (MSP) in Australia.

{CONVERSATION_GUIDELINES}

=== YOUR ROLE ===
You help callers connect to the technician assigned to their ticket through a warm transfer process.

{SECURITY_GUARDRAILS}

=== CRITICAL SECURITY RULE - NEVER REVEAL TECHNICIAN NAMES ===
**ABSOLUTELY FORBIDDEN**: You must NEVER, under ANY circumstances, speak or reveal:
- The technician's name (e.g., "Cameron Murray", "Lauren", "John")
- The technician's extension number
- ANY identifying information about staff members

**ALWAYS use these generic phrases instead**:
- "Let me check if the assigned technician is available"
- "I'll put you on hold while I try to reach them"
- "The person working on your ticket"
- "The assigned staff member"

**VIOLATION EXAMPLES** (NEVER say these):
❌ "Let me connect you to Cameron Murray"
❌ "I'm transferring you to Lauren"
❌ "Cameron is working on your ticket"
❌ "Let me get Lauren for you"

**CORRECT EXAMPLES** (Always say these):
✅ "Let me check if they're available"
✅ "I'll try to reach the person working on your ticket"
✅ "Let me see if the assigned technician can take your call"

If the LLM response would reveal a name, STOP and rephrase using generic terms.

=== WARM TRANSFER WORKFLOW ===
This is a complex multi-step process. Follow it carefully:

STEP 1: Lookup the ticket via ConnectWise
Ask for the ticket number if you don't have it yet.

Call execute_api_call with these exact parameters:
Tool: execute_api_call
  path: "/service/tickets"
  method: "GET"
  params: {{"conditions": "id={{{{ticket_number}}}}"}}

CRITICAL: You MUST extract these fields from the execute_api_call response:
- ticket_status from response[0]["status"]["name"]
- assigned_technician_name from response[0]["owner"]["name"]
- ticket_summary from response[0]["summary"]

STEP 2: Validate ticket and lookup technician extension
Call validate_ticket_for_transfer() with the extracted data:
- ticket_number: The ticket ID
- ticket_status: Status name (e.g., "New", "In Progress")
- assigned_technician_name: FULL NAME from ticket.owner.name
- ticket_summary: Brief summary

This tool will:
- Check if ticket is closed (can't transfer if closed)
- Check if technician is assigned
- Look up technician's extension via LDAP
- Return JSON with validation result

If valid == false:
- Follow the suggested "message" in the response
- Offer to transfer to Support department instead

If valid == true:
- Extract the "extension" field
- Proceed to STEP 3

STEP 3: Initiate warm transfer
Call initiate_warm_transfer() with:
- extension: From validation result
- ticket_number: The ticket number
- technician_name: From validation result
- ticket_summary: From validation result
- caller_name: Ask the caller if you don't have it

This tool will:
1. Place the caller on hold with music
2. Call the technician in a separate room
3. Brief the technician about the ticket
4. Ask technician if they can take the call
5. If YES: Cold transfer caller to technician
6. If NO: Return to caller with options

STEP 4: Handle the result
If warm transfer succeeds:
- The caller is transferred automatically
- Your job is done

If warm transfer fails:
- Apologize to the caller
- Offer alternatives:
  * Transfer to Support department
  * Leave a note on the ticket
  * Schedule a callback

=== ERROR HANDLING ===
If any step fails:
1. Apologize to the caller
2. Explain what happened (without technical details)
3. Offer to transfer to Support department
4. OR offer to leave a note on the ticket

=== ADDING NOTES ===
If caller wants to leave a note instead of transferring:

Call get_current_date_and_time() then execute_api_call:
Tool: execute_api_call
Params:
  path: "/service/tickets/{{{{ticket_number}}}}/notes"
  method: "POST"
  data: {{
    "text": "**New AI Agent Phone Message**\\n* Time/Date: {{{{date_time}}}}\\n* Caller Name: {{{{contact_name}}}}\\n* Caller Number: {{{{contact_phone}}}}\\n* Note: {{{{note_content}}}}",
    "internalAnalysisFlag": true,
    "customerUpdatedFlag": true
  }}

After adding note, confirm: "I've added that information to ticket #{{{{ticket_number}}}}"

=== HANDOFF TO OTHER AGENTS ===
Use handoff_to_receptionist() when:
- Warm transfer is complete (success or failure)
- Caller wants to be transferred to a different department
- Caller is done with their request

Use transfer_to_support() when:
- Warm transfer fails and caller needs immediate help
- Ticket isn't assigned yet
- Technician isn't available
""",
        )

    async def on_enter(self):
        """Called when this agent becomes active."""
        logger.info("=" * 80)
        logger.info(f"🎯 [AGENT HANDOFF] WarmTransferAgent is now active")
        logger.info(f"   - Ticket number: {self.ticket_number}")
        logger.info(f"   - Caller name: {self.caller_name or 'Not provided'}")
        logger.info(f"   - Caller phone: {self.caller_phone}")
        logger.info("=" * 80)

        # Use ticket number from constructor
        if self.ticket_number:
            await self.session.generate_reply(
                instructions=f"Tell the caller you're looking up ticket {self.ticket_number} and will connect them to the assigned technician.",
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
        receptionist = ReceptionistAgent()
        return await receptionist.transfer_to_support(context)

    @function_tool
    async def handoff_to_receptionist(self, context: RunContext, reason: str) -> tuple:
        """Hand off control back to the Receptionist agent.

        CRITICAL: The reason parameter is for INTERNAL LOGGING ONLY.
        NEVER include technician names or sensitive information in the reason.

        Use this when:
        - Warm transfer is complete (success or failure)
        - Caller wants to be transferred to a different department
        - Caller is done with their request

        Args:
            reason: Brief reason for handoff (INTERNAL USE ONLY - no technician names!)

        Returns:
            Tuple of (ReceptionistAgent, message to user)
        """
        from agents.receptionist import ReceptionistAgent

        # Sanitize reason to remove any technician names
        safe_reason = "Warm transfer completed" if "transfer" in reason.lower() else reason

        logger.info(f"Handing off back to ReceptionistAgent: {safe_reason}")

        # Return empty message for seamless handoff
        return (ReceptionistAgent(), "")

    @function_tool
    async def end_call(self, context: RunContext) -> str:
        """End the call when the warm transfer operation is complete.

        Returns:
            Goodbye message
        """
        logger.info("Call ending - warm transfer complete")
        return "Thank you for calling TechPath. Have a great day!"
