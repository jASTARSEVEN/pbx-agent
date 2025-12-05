"""
TechPath PBX Receptionist Agent

This agent handles transfers to appropriate departments.
"""

from livekit.agents import Agent, RunContext, function_tool, ToolError, get_job_context
from livekit import api
import logging
import os
import asyncio

logger = logging.getLogger(__name__)

from shared.instructions import SECURITY_GUARDRAILS, build_agent_instructions
from shared.context import CallContext

class ReceptionistAgent(Agent):
    """Main receptionist agent for TechPath PBX system."""

    def __init__(self, call_context: CallContext):
        self.call_context = call_context
        
        context_note = ""
        if call_context.caller_name:
            context_note = f"Caller is {call_context.caller_name}"
        
        super().__init__(
            instructions=build_agent_instructions(
                role="receptionist",
                capabilities=[
                    "Transfer to Sales (301), Support (351), or Accounts (302)",
                    "Handle transfer confirmations"
                ],
                context_note=context_note,
                additional_info="""
                    **WORKFLOWS**:
                    - Suggest the most appropriate department based on their request
                    - Confirm the department choice with the caller before transferring
                    - Transfer them to the correct department

                    **DEPARTMENTS**:
                    - Sales (301): New services, quotes, purchasing
                    - Support (351): Technical issues, IT problems
                    - Accounts (302): Billing, invoices, payments

                    **CRITICAL**:
                    - NEVER call a transfer function until the caller has explicitly confirmed.
                    - Ask "Would you like me to transfer you to [Department]?" and wait for yes/confirmation.
                    - Transfer happens silently - don't say "transferring now".
                    - If unclear whether they confirmed, ask again: "Should I transfer you to [Department]?"

                    After transfer, call handoff_to_coordinator() to check if caller needs anything else."""
            )
        )

    async def on_enter(self):
        """Called when this agent becomes active."""
        logger.info("[AGENT HANDOFF] ReceptionistAgent is now active")
        logger.info(f"Context: {self.call_context.get_context_summary()}")
        logger.info("=" * 80)
        
        if self.call_context.routing_intent:
            intent = self.call_context.routing_intent.lower()
            logger.info(f"   Auto-transfer intent detected: {intent}")
            
            transfer_map = {
                "sales": ("301", "Sales"),
                "support": ("351", "Support"),
                "accounts": ("302", "Accounts"),
                "billing": ("302", "Accounts"),
                "technical": ("351", "Support"),
            }
            
            if intent in transfer_map:
                extension, department = transfer_map[intent]
                logger.info(f"   Executing auto-transfer to {department} ({extension})")
                
                self.call_context.routing_intent = None
                
                try:
                    await self._execute_transfer(extension, department)
                except Exception as e:
                    logger.error(f"Auto-transfer failed: {e}")
                    # Let the agent handle it conversationally if auto-transfer fails
                    await self.session.generate_reply(
                        instructions=f"Apologize that there was an issue with the transfer to {department}. Ask if they'd like to try again.",
                        allow_interruptions=True
                    )
            else:
                logger.warning(f"   Unknown routing intent: {intent}")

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

            job_ctx = get_job_context()
            room = job_ctx.room

            sip_participant = None
            for participant in room.remote_participants.values():
                if "sip" in participant.identity.lower():
                    sip_participant = participant
                    logger.info(f"Found SIP participant: {participant.identity}")
                    break

            if not sip_participant:
                logger.error(f"No SIP participant found in room. Remote participants: {[p.identity for p in room.remote_participants.values()]}")
                raise ToolError("I apologize, but I'm having trouble identifying your call. Please try again.")

            transfer_to = f"sip:{extension}@{os.getenv('VODIA_PBX_DOMAIN', 'pbx.techpath.cloud')}"

            logger.info(f"Attempting transfer to {department_name} with destination: {transfer_to}")

            transfer_request = api.TransferSIPParticipantRequest(
                room_name=room.name,
                participant_identity=sip_participant.identity,
                transfer_to=transfer_to,
                play_dialtone=False
            )

            asyncio.create_task(job_ctx.api.sip.transfer_sip_participant(transfer_request))

            logger.info(f"Transfer initiated to {department_name}: {transfer_to}")
            return ""

        except Exception as e:
            logger.error(f"Error in transfer_to_{department_name.lower()}: {str(e)}")
            error_msg = str(e)
            if "403" in error_msg or "FORBIDDEN" in error_msg:
                logger.error("SIP 403 FORBIDDEN - Check Vodia PBX transfer permissions")
            raise ToolError("I'm sorry, but I'm unable to complete the transfer right now. Please hold while I connect you to someone who can help.")

    @function_tool
    async def handoff_to_ticket_handler(self, context: RunContext, reason: str, caller_name: str = "", ticket_number: str = "") -> tuple:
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
            caller_name: The caller's name if they mentioned it (optional)
            ticket_number: Ticket number if caller mentioned it (optional)

        Returns:
            Tuple of (TicketHandlerAgent, message to user)
        """
        from agents.ticket_handler import TicketHandlerAgent

        if caller_name:
            self.call_context.set_caller_info(name=caller_name)
        if ticket_number:
            self.call_context.set_current_ticket(ticket_number)
        self.call_context.record_handoff("ticket_handler")

        logger.info(f" [HANDOFF TO TICKET HANDLER]")
        logger.info(f"   Reason: {reason}")
        logger.info(f"   Context: {self.call_context.get_context_summary()}")

        return (TicketHandlerAgent(self.call_context), "")

    @function_tool
    async def handoff_to_warm_transfer(self, context: RunContext, ticket_number: str, caller_name: str = "") -> tuple:
        """Hand off control to the Warm Transfer agent.

        IMPORTANT: This handoff is INVISIBLE to the caller. Do NOT say anything about transferring or handing off.
        Just seamlessly switch to the warm transfer workflow.

        Use this when the caller wants to speak to the technician assigned to their ticket.

        Args:
            ticket_number: The ticket number the caller mentioned
            caller_name: Caller's name if known (optional)

        Returns:
            Tuple of (WarmTransferAgent, message to user)
        """
        from agents.warm_transfer import WarmTransferAgent

        if caller_name:
            self.call_context.set_caller_info(name=caller_name)
        self.call_context.set_current_ticket(ticket_number)
        self.call_context.record_handoff("warm_transfer")

        logger.info(f" [HANDOFF TO WARM TRANSFER]")
        logger.info(f"   Ticket: {ticket_number}")
        logger.info(f"   Context: {self.call_context.get_context_summary()}")

        return (WarmTransferAgent(self.call_context), "")

    @function_tool
    async def handoff_to_coordinator(self, context: RunContext, reason: str = "") -> tuple:
        """Hand off control back to the Coordinator agent.

        Use this when:
        - Transfer is complete
        - Caller's request has been addressed
        - Ready to ask if caller needs anything else
        
        Args:
            reason: Brief reason for handoff (optional, for logging)
        
        Returns:
            Tuple of (CoordinatorAgent, message)
        """
        from entrypoint import CoordinatorAgent
        
        if reason:
            self.call_context.add_task(reason)
        self.call_context.record_handoff("coordinator")
        
        logger.info(f" [HANDOFF TO COORDINATOR] Reason: {reason or 'task complete'}")
        logger.info(f"   Context: {self.call_context.get_context_summary()}")
        
        return (CoordinatorAgent(self.call_context), "Is there anything else I can help you with today?")
