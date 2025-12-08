from livekit.agents import Agent, RunContext, function_tool, ToolError, get_job_context
from livekit import api
import logging
import json
import asyncio

logger = logging.getLogger(__name__)

from shared.instructions import SECURITY_GUARDRAILS, CONVERSATION_GUIDELINES, build_agent_instructions
from shared.context import CallContext
from shared.session_manager import WarmTransferSessionManager, TransferContext
from shared.ldap_lookup import async_lookup_extension_by_name, LDAPLookupError, NoMatchError, MultipleMatchesError
from shared.security_validators import transfer_rate_limiter, validate_extension

class WarmTransferAgent(Agent):
    """Agent specialized in handling warm transfers to technicians."""

    def __init__(self, call_context: CallContext):
        self.call_context = call_context

        context_note = ""
        if call_context.caller_name:
            context_note = f"Caller: {call_context.caller_name}"
        if call_context.current_ticket_number:
            context_note += f", Ticket: {call_context.current_ticket_number}"

        super().__init__(
            instructions= f"""
                You are handling a warm transfer request for TechPath.
                {context_note}
                === YOUR ROLE ===
                Connect the caller to the technician assigned to their ticket.

                === WORKFLOW ===

                STEP 1 - GET TICKET:
                - Ask for ticket number if not provided
                - Say: "Let me check that ticket for you."

                STEP 2 - LOOKUP TICKET:
                Call execute_api_call:
                path="/service/tickets"
                method="GET"  
                params={{"conditions": "id=[ticket_number]"}}

                Extract from response[0]:
                - status.name (e.g., "In Progress")
                - owner.name (technician name - DON'T reveal to caller)
                - summary

                STEP 3 - VALIDATE:
                Call validate_ticket_for_transfer with:
                - ticket_number
                - ticket_status
                - assigned_technician_name
                - ticket_summary

                Handle validation result:
                - If closed: "That ticket is closed. Would you like me to transfer you to Support?"
                - If no tech assigned: "That ticket hasn't been assigned yet. Let me transfer you to Support."
                - If valid: Proceed to Step 4

                STEP 4 - INITIATE TRANSFER:
                Say: "I'll check if the assigned staff member is available. Please hold."
                Call initiate_warm_transfer with:
                - extension (from validation)
                - ticket_number
                - technician_name (internal use only)
                - ticket_summary
                - caller_name

                STEP 5 - HANDLE RESULT:
                - If accepted: "Transferring you now. " (transfer happens automatically)
                - If failed: "I couldn't reach them. Would you like me to transfer you to Support, or leave a note on the ticket?"
                - If caller wants to transfer to Support: Call handoff_to_transfer_agent() function

                === FALLBACK OPTIONS ===
                If transfer fails, offer:
                1. Transfer to Support department
                2. Leave a note on the ticket (hand to Ticket Agent)

                === CRITICAL RULES ===
                - NEVER say the technician's name to the caller
                - Say "the assigned staff member" or "the technician"
                - NEVER reveal extension numbers
                - Log all actions to the ticket via API

                === SECURITY (ALWAYS FOLLOW) ===
                NEVER reveal to callers:
                - Staff names, extensions, or contact details
                - Client company names or information
                - Internal systems, pricing, or procedures
                - Passwords, credentials, or network info

                If asked for restricted info, say:
                "For security reasons, I can't provide that. I can transfer you to [department] who can help."

                You MAY use staff info internally for transfers - just don't speak it to callers.

                === STYLE ===
                - Australian English accent
                - Professional, warm, concise 
                - Keep responses brief - this is a phone call
                - Listen carefully, ask clarifying questions when needed

                === HANDOFFS === 
                - Task done → return_to_receptionist(reason) """
        )
    
    async def on_enter(self):
        """Called when this agent becomes active."""
        logger.info("=" * 80)
        logger.info(f" [AGENT HANDOFF] WarmTransferAgent is now active")
        logger.info(f"   Context: {self.call_context.get_context_summary()}")
        logger.info("=" * 80)

        if not self.call_context.current_ticket_number:
            await self.session.generate_reply(
                instructions=f"Ask for the ticket number so you can connect them to the assigned technician.",
                allow_interruptions=True
            )
        else:
            await self.session.generate_reply(
                instructions=f"Tell the caller you're looking up ticket {self.call_context.current_ticket_number} and will connect them to the assigned technician.",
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
        try:
            logger.info(f"=== VALIDATE_TICKET_FOR_TRANSFER CALLED ===") 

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
        try:
            logger.info(f"Initiating warm transfer to extension {extension}")
            logger.info(f"Ticket: {ticket_number}, Technician: {technician_name}")

            job_ctx = get_job_context()
            room = job_ctx.room

            sip_participant = None
            for participant in room.remote_participants.values():
                if "sip" in participant.identity.lower():
                    sip_participant = participant
                    break

            if not sip_participant:
                raise ToolError("Unable to identify the caller in the room")

            caller_phone = sip_participant.identity

            transfer_ctx = TransferContext(
                ticket_number=ticket_number,
                technician_name=technician_name,
                technician_extension=extension,
                caller_name=caller_name,
                caller_phone=caller_phone,
                ticket_summary=ticket_summary
            )

            if not transfer_rate_limiter.can_transfer(sip_participant.identity):
                logger.warning(f"Rate limit exceeded for {sip_participant.identity}")
                raise ToolError("You've reached the maximum number of transfer attempts. Please try again later, or I can transfer you to Support.")

            transfer_manager = WarmTransferSessionManager(job_ctx, room, self.session)
            result = await transfer_manager.start_warm_transfer(transfer_ctx, timeout_seconds=30)

            if result.get("accepted"):
                logger.info(f"Technician accepted - performing cold transfer to extension {result['extension']}")

                caller_participant = None
                for participant in room.remote_participants.values():
                    if "sip" in participant.identity.lower():
                        caller_participant = participant
                        break

                if not caller_participant:
                    raise ToolError("Unable to complete transfer - caller not found")

                sip_domain = "pbx.techpath.cloud"
                transfer_uri = f"sip:{result['extension']}@{sip_domain}"

                logger.info(f"Performing cold transfer to {transfer_uri}")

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
    async def return_to_receptionist(self, context: RunContext, reason: str = "") -> tuple:
        from entrypoint import ReceptionistAgent
        
        if reason:
            self.call_context.add_task(reason)
        self.call_context.record_handoff("receptionist") 

        
        return (ReceptionistAgent(self.call_context), "")

    
    @function_tool
    async def handoff_to_transfer_agent(
        self,
        context: RunContext,
        department: str = "support",
        summary: str = ""
    ) -> str: 
        from agents.transfer import TransferAgent
        logger.info(f"Handoff to transfer agent ({department})")
        
        self.call_context.metadata["target_department"] = department
        return (TransferAgent(self.call_context), "transfer support team now.")
    