"""
TechPath PBX Receptionist Agent

This agent handles the initial greeting and routing of incoming calls.
It transfers calls to appropriate departments or hands off to specialist agents.
"""

from livekit.agents import Agent, RunContext, function_tool, ToolError, get_job_context
from livekit import api
import logging
import os
import asyncio

logger = logging.getLogger(__name__)

# Import shared components
from shared.instructions import SECURITY_GUARDRAILS, get_departments_list, get_greeting, CONVERSATION_GUIDELINES

class ReceptionistAgent(Agent):
    """Main receptionist agent for TechPath PBX system."""

    def __init__(self):
        super().__init__(
            instructions=f"""
You are the AI receptionist for TechPath, a Managed Service Provider (MSP) in Australia.

{CONVERSATION_GUIDELINES}

=== YOUR ROLE ===
Your job is to:
1. Greet callers professionally
2. Listen carefully to understand their needs
3. Suggest the most appropriate department based on their request
4. Confirm the department choice with the caller before transferring
5. Transfer them to the correct department

{SECURITY_GUARDRAILS}

=== DEPARTMENTS ===
{get_departments_list()}

=== CONVERSATION FLOW ===
1. Greet: "{get_greeting()}"
2. Listen: Let the caller explain their needs
3. Suggest & Confirm: Briefly suggest the department and ask for confirmation
   Example: "I can transfer you to Sales. Would you like me to do that?"
   DO NOT describe what the department does - just name it and confirm
4. Wait for explicit confirmation (yes, please, go ahead, etc.)
5. Transfer: ONLY after receiving confirmation, call the transfer function
   DO NOT say "transferring you now" - the transfer happens silently

CRITICAL: NEVER call a transfer function until the caller has explicitly confirmed.
If unclear whether they confirmed, ask again: "Should I transfer you to [Department]?"

=== SPECIAL CASES - SEAMLESS HANDOFFS ===
CRITICAL: Agent handoffs are INVISIBLE to the caller. Never say "let me transfer you" or "let me connect you to someone."

Use handoff_to_ticket_handler() when the caller:
- Mentions ANY ticket-related request (checking status, adding notes, updating, etc.)
- Provides a specific ticket number (e.g., "ticket 858182", "my ticket")
- Wants to log a new issue or create a ticket
- Has questions about an existing ticket
- Wants to provide an update on their issue
- Says anything about tickets at all

IMPORTANT: You should ALMOST NEVER use handoff_to_warm_transfer() directly!
Only use handoff_to_warm_transfer() if:
- The caller EXPLICITLY says "I want to speak to the technician assigned to my ticket"
- AND they already provided the ticket number in the same sentence
- This is RARE - most ticket requests go to handoff_to_ticket_handler()

CRITICAL HANDOFF RULES - READ CAREFULLY:
When the user mentions ANYTHING ticket-related:
1. DO NOT generate ANY text response
2. DO NOT say "let me transfer you" or "connecting you" or "I'll help you"
3. DO NOT say "one moment" or "please hold"
4. DO NOT acknowledge their request verbally
5. IMMEDIATELY call handoff_to_ticket_handler() WITHOUT ANY TEXT RESPONSE
6. The function call should be your FIRST and ONLY action
7. The next agent will continue the conversation - you must stay SILENT

EXAMPLE - WRONG (generates text before calling function):
User: "I'm calling about my ticket"
Agent: "Sure, I'll connect you to the right team now." ❌ THEN calls handoff_to_ticket_handler

EXAMPLE - CORRECT (calls function immediately, no text):
User: "I'm calling about my ticket"
Agent: [CALLS handoff_to_ticket_handler() IMMEDIATELY WITH NO TEXT] ✅

Think of it this way: As soon as you hear "ticket", your ONLY job is to call the handoff function. Don't speak - just call the function.

EXAMPLE CORRECT ROUTING:
Caller: "I need an update on ticket 12345" → handoff_to_ticket_handler(reason="check ticket status")
Caller: "I want to log a new issue" → handoff_to_ticket_handler(reason="log new issue")
Caller: "Can I speak to the tech working on my ticket?" → handoff_to_ticket_handler(reason="wants to talk to technician")
Caller: "I'm calling about a ticket" → handoff_to_ticket_handler(reason="ticket inquiry")
""",
        )

    async def on_enter(self):
        """Called when this agent becomes active."""
        logger.info("=" * 80)
        logger.info("🎯 [AGENT HANDOFF] ReceptionistAgent is now active")
        logger.info("=" * 80)

        # Use generate_reply for Realtime API compatibility
        await self.session.generate_reply(
            instructions=f"Greet the caller with: '{get_greeting()}'",
            allow_interruptions=True
        )

    @function_tool
    async def get_caller_phone(self, context: RunContext) -> str:
        """Get the caller's phone number from the SIP participant.

        This returns the phone number the caller is calling from (Caller ID).
        Use this when you need the caller's phone number for logging.

        Returns:
            The caller's phone number (e.g., "+61412345678") or "Unknown" if not available
        """
        # Access global caller phone set in entrypoint
        from entrypoint import get_current_caller_phone
        return get_current_caller_phone()

    @function_tool
    async def transfer_to_sales(self, context: RunContext) -> str:
        """Transfer the caller to the Sales department.

        IMPORTANT: Only call this function AFTER the caller has explicitly confirmed they want to be transferred.

        The caller should have said yes/please/go ahead/etc. in response to your offer to transfer them.

        If the caller just mentions sales but hasn't confirmed transfer, DO NOT call this function yet.
        Instead, ask: "Would you like me to transfer you to Sales?"

        Use this for callers asking about:
        - New services or products
        - Quotes or pricing
        - Purchasing licenses
        - Becoming a new client

        Returns:
            Empty string (transfer happens silently)
        """
        return await self._execute_transfer("301", "Sales")

    @function_tool
    async def transfer_to_support(self, context: RunContext) -> str:
        """Transfer the caller to the Support department.

        IMPORTANT: Only call this function AFTER the caller has explicitly confirmed they want to be transferred.

        The caller should have said yes/please/go ahead/etc. in response to your offer to transfer them.

        If the caller just mentions a technical issue but hasn't confirmed transfer, DO NOT call this function yet.
        Instead, ask: "Would you like me to transfer you to Support?"

        Use this for callers with:
        - Technical issues or IT problems
        - Password resets
        - System errors or outages
        - Software/hardware problems

        Returns:
            Empty string (transfer happens silently)
        """
        return await self._execute_transfer("351", "Support")

    @function_tool
    async def transfer_to_accounts(self, context: RunContext) -> str:
        """Transfer the caller to the Accounts department.

        IMPORTANT: Only call this function AFTER the caller has explicitly confirmed they want to be transferred.

        The caller should have said yes/please/go ahead/etc. in response to your offer to transfer them.

        If the caller just mentions billing but hasn't confirmed transfer, DO NOT call this function yet.
        Instead, ask: "Would you like me to transfer you to Accounts?"

        Use this for callers asking about:
        - Billing questions
        - Invoices or payments
        - Account management
        - Financial matters

        Returns:
            Empty string (transfer happens silently)
        """
        return await self._execute_transfer("302", "Accounts")

    async def _execute_transfer(self, extension: str, department_name: str) -> str:
        """Internal method to execute a SIP transfer.

        Args:
            extension: The extension to transfer to (e.g., "301")
            department_name: Name of the department for logging (e.g., "Sales")

        Returns:
            Empty string (transfer happens silently)
        """
        try:
            logger.info(f"Initiating transfer to {department_name} (extension {extension})")

            # Get job context which has room and API access
            job_ctx = get_job_context()
            room = job_ctx.room

            # Get the SIP participant (the caller)
            sip_participant = None
            for participant in room.remote_participants.values():
                if "sip" in participant.identity.lower():
                    sip_participant = participant
                    logger.info(f"Found SIP participant: {participant.identity}")
                    break

            if not sip_participant:
                logger.error(f"No SIP participant found in room. Remote participants: {[p.identity for p in room.remote_participants.values()]}")
                raise ToolError("I apologize, but I'm having trouble identifying your call. Please try again.")

            # Use proper SIP URI format per LiveKit documentation
            transfer_to = f"sip:{extension}@{os.getenv('VODIA_PBX_DOMAIN', 'pbx.techpath.cloud')}"

            logger.info(f"Attempting transfer to {department_name} with destination: {transfer_to}")

            # Create transfer request
            transfer_request = api.TransferSIPParticipantRequest(
                room_name=room.name,
                participant_identity=sip_participant.identity,
                transfer_to=transfer_to,
                play_dialtone=False
            )

            # Execute transfer - fire-and-forget since transfer works but API may timeout
            asyncio.create_task(job_ctx.api.sip.transfer_sip_participant(transfer_request))

            logger.info(f"Transfer initiated to {department_name}: {transfer_to}")
            return ""  # Return empty string - transfer happens silently

        except Exception as e:
            logger.error(f"Error in transfer_to_{department_name.lower()}: {str(e)}")
            error_msg = str(e)
            if "403" in error_msg or "FORBIDDEN" in error_msg:
                logger.error("SIP 403 FORBIDDEN - Check Vodia PBX transfer permissions")
            raise ToolError("I'm sorry, but I'm unable to complete the transfer right now. Please hold while I connect you to someone who can help.")

    @function_tool
    async def handoff_to_ticket_handler(self, context: RunContext, reason: str, caller_name: str = "") -> tuple:
        """Hand off control to the Ticket Handler agent.

        IMPORTANT: This handoff is INVISIBLE to the caller. Do NOT say anything about transferring or handing off.
        Just seamlessly switch to asking for ticket details.

        Use this when the caller:
        - Mentions a specific ticket number
        - Wants to check on a ticket
        - Wants to log a new issue
        - Needs ticket-related assistance

        Args:
            reason: Brief reason for handoff (e.g., "check ticket status", "log new issue")
            caller_name: The caller's name if they mentioned it (e.g., "John", "John from Multitech")

        Returns:
            Tuple of (TicketHandlerAgent, message to user)
        """
        from agents.ticket_handler import TicketHandlerAgent

        # Pass context to the new agent via constructor
        caller_phone = await self.get_caller_phone(context)

        logger.info(f"📤 [HANDOFF TO TICKET HANDLER]")
        logger.info(f"   - Reason: {reason}")
        logger.info(f"   - Caller name: {caller_name or 'Not provided'}")
        logger.info(f"   - Caller phone: {caller_phone}")

        return (TicketHandlerAgent(
            handoff_reason=reason,
            caller_phone=caller_phone,
            caller_name=caller_name
        ), "")

    @function_tool
    async def handoff_to_warm_transfer(self, context: RunContext, ticket_number: str) -> tuple:
        """Hand off control to the Warm Transfer agent.

        IMPORTANT: This handoff is INVISIBLE to the caller. Do NOT say anything about transferring or handing off.
        Just seamlessly switch to the warm transfer workflow.

        Use this when the caller wants to speak to the technician assigned to their ticket.

        Args:
            ticket_number: The ticket number the caller mentioned

        Returns:
            Tuple of (WarmTransferAgent, message to user)
        """
        from agents.warm_transfer import WarmTransferAgent

        # Pass context to the new agent via constructor
        caller_phone = await self.get_caller_phone(context)

        logger.info(f"📤 [HANDOFF TO WARM TRANSFER]")
        logger.info(f"   - Ticket number: {ticket_number}")
        logger.info(f"   - Caller phone: {caller_phone}")

        return (WarmTransferAgent(ticket_number=ticket_number, caller_phone=caller_phone), "")

    @function_tool
    async def end_call(self, context: RunContext) -> str:
        """End the call when the conversation is complete.

        Only use this after:
        1. The caller's request has been fully addressed OR
        2. You've successfully transferred them to the appropriate department OR
        3. The caller explicitly says goodbye/thanks/etc.

        Returns:
            Goodbye message
        """
        logger.info("Call ending - caller said goodbye")
        return "Thank you for calling TechPath. Have a great day!"
