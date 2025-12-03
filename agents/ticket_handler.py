"""
TechPath PBX Ticket Handler Agent

This agent handles all ticket-related operations:
- Looking up existing tickets
- Creating new tickets
- Adding notes to tickets
"""

from livekit.agents import Agent, RunContext, function_tool, ToolError
from datetime import datetime
import logging
import json

logger = logging.getLogger(__name__)

# Import shared components
from shared.instructions import SECURITY_GUARDRAILS, CONVERSATION_GUIDELINES, build_agent_instructions
from shared.context import CallContext

class TicketHandlerAgent(Agent):
    """Agent specialized in handling ConnectWise ticket operations."""

    def __init__(self, call_context: CallContext):
        self.call_context = call_context

        # Build context note
        context_note = ""
        if call_context.caller_name:
            context_note = f"Caller: {call_context.caller_name}. DON'T ask for name again."
        if call_context.current_ticket_number:
            context_note += f" Current ticket: {call_context.current_ticket_number}"

        super().__init__(
            instructions=build_agent_instructions(
                role="ticket specialist",
                capabilities=[
                    "Look up tickets by number (execute_api_call)",
                    "Create new tickets",
                    "Add notes to tickets",
                    "Provide ticket status"
                ],
                context_note=context_note,
                additional_info="""
                    **WORKFLOWS**:

                    **TICKET LOOKUP**: execute_api_call with path="/service/tickets", method="GET", params={"conditions": "id={ticket_number}"}

                    **TICKET CREATION**: execute_api_call with path="/service/tickets", method="POST", body with summary, board_id: 21, company_id: 250, status_id: 442, priority_id: 8, type_id: 194, source_id: 1

                    **ADD NOTE**: execute_api_call with path="/service/tickets/{ticket_number}/notes", method="POST" data={
                        "text": "**AI Agent Action**\n* Time/Date: {timestamp}\n* Action: Looked up ticket details for warm transfer request",
                        "internalAnalysisFlag": true
                    }

                    **HANDOFFS**:
                    - Caller wants technician → handoff_to_warm_transfer(ticket_number)
                    - Task done → handoff_to_coordinator(reason)

                    Use call_context to access caller info. Update it when learning new details."""
            )
        )

    async def on_enter(self):
        """Called when this agent becomes active."""
        logger.info("=" * 80)
        logger.info(f"🎯 [AGENT HANDOFF] TicketHandlerAgent is now active")
        logger.info(f"   Context: {self.call_context.get_context_summary()}")
        logger.info("=" * 80)

        # Check if we have a current ticket to work on
        if self.call_context.current_ticket_number:
            await self.session.generate_reply(
                instructions=f"The caller is asking about ticket {self.call_context.current_ticket_number}. Look it up and provide status.",
                allow_interruptions=True
            )
        else:
            # Ask what they need
            await self.session.generate_reply(
                instructions="Ask if they have a ticket number to check or want to create a new ticket.",
                allow_interruptions=True
            )

    @function_tool
    async def get_caller_phone(self, context: RunContext) -> str:
        """Get the caller's phone number from the SIP participant.

        This returns the phone number the caller is calling from (Caller ID).
        Use this when you need the caller's phone number for tickets or notes.

        Returns:
            The caller's phone number (e.g., "+61412345678") or "Unknown" if not available
        """
        # Access utility function from entrypoint
        from entrypoint import get_current_caller_phone
        return get_current_caller_phone()

    @function_tool
    async def get_current_date_and_time(self, context: RunContext) -> str:
        """Get the current date and time in Australian format.

        Use this when adding notes to tickets.

        Returns:
            Current date and time (e.g., "November 17, 2025 at 03:45 PM")
        """
        current_datetime = datetime.now().strftime("%B %d, %Y at %I:%M %p")
        return f"The current date and time is {current_datetime}"

    @function_tool
    async def handoff_to_coordinator(self, context: RunContext, reason: str = "") -> tuple:
        """Hand off control back to the Coordinator agent.

        Use this when:
        - Ticket operation is complete (looked up, created, note added)
        - Caller is satisfied with the ticket work
        - Ready to ask if caller needs anything else

        Args:
            reason: Brief reason for handoff (optional, for logging)

        Returns:
            Tuple of (CoordinatorAgent, message to user)
        """
        from entrypoint import CoordinatorAgent

        # Update context
        if reason:
            self.call_context.add_task(reason)
        self.call_context.record_handoff("coordinator")

        logger.info(f"📤 [HANDOFF TO COORDINATOR] Reason: {reason or 'ticket work complete'}")
        logger.info(f"   Context: {self.call_context.get_context_summary()}")

        return (CoordinatorAgent(self.call_context), "Is there anything else I can help you with today?")

    @function_tool
    async def handoff_to_warm_transfer(self, context: RunContext, ticket_number: str = "") -> tuple:
        """Hand off control to the Warm Transfer agent.

        CRITICAL: This handoff is INVISIBLE to the caller.
        DO NOT say "I'll connect you" or "transferring you" or "please hold".
        Just call this function silently and the WarmTransferAgent will continue seamlessly.

        Use this when the caller wants to speak to the technician assigned to their ticket.

        Args:
            ticket_number: The ticket number (optional if already in context)

        Returns:
            Tuple of (WarmTransferAgent, empty message for seamless handoff)
        """
        from agents.warm_transfer import WarmTransferAgent

        # Update context with ticket number if provided
        if ticket_number:
            self.call_context.set_current_ticket(ticket_number)
        self.call_context.record_handoff("warm_transfer")

        logger.info(f"📤 [HANDOFF TO WARM TRANSFER]")
        logger.info(f"   Context: {self.call_context.get_context_summary()}")

        return (WarmTransferAgent(self.call_context), "")

