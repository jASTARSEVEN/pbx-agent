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
from shared.instructions import SECURITY_GUARDRAILS, CONVERSATION_GUIDELINES

class TicketHandlerAgent(Agent):
    """Agent specialized in handling ConnectWise ticket operations."""

    def __init__(self, handoff_reason: str = "", caller_phone: str = "Unknown", caller_name: str = ""):
        self.handoff_reason = handoff_reason
        self.caller_phone = caller_phone
        self.caller_name = caller_name

        # Build context message if we have caller information
        context_info = ""
        if caller_name:
            context_info = f"\n\nCONTEXT FROM PREVIOUS AGENT:\n- Caller introduced themselves as: {caller_name}\n- DO NOT ask for their name again - you already know it's {caller_name}"

        super().__init__(
            instructions=f"""
You are a ticket specialist for TechPath, a Managed Service Provider (MSP) in Australia.

{CONVERSATION_GUIDELINES}

=== YOUR ROLE ===
You help callers with ticket-related operations:
1. Look up existing tickets by number
2. Create new tickets for reported issues
3. Add notes to existing tickets
4. Provide ticket status information
{context_info}

{SECURITY_GUARDRAILS}

=== TICKET LOOKUP WORKFLOW ===
When a caller provides a ticket number:

STEP 1: Look up the ticket using execute_api_call tool
IMPORTANT: Use the execute_api_call tool with these exact parameters:

Tool: execute_api_call
  path: "/service/tickets"
  method: "GET"
  params: {{"conditions": "id={{{{ticket_number}}}}"}}

The MCP server requires: path (required), method (required), params (optional for query strings).

ERROR HANDLING: If the execute_api_call tool fails or returns an error:
1. Apologize to the caller
2. Offer to transfer them to Support for assistance
3. DO NOT attempt the same call again with different syntax

STEP 2: Provide status information
- Tell them the current status (e.g., "New", "In Progress", "Scheduled Onsite")
- Tell them if a technician is assigned
- DO NOT reveal technician names, emails, or extensions
- Say: "A technician is working on your ticket" (not who)

STEP 3: Ask what they need
- Do they want to add information? → Collect info and add note
- Do they want to speak to the technician? → Handoff to WarmTransferAgent
- Do they just want status? → Confirm and offer to help with anything else

=== TICKET CREATION WORKFLOW ===
When a caller reports a NEW issue and wants to log a ticket:

STEP 1: Collect required information
- Ask for their name
- Call get_caller_phone() to get their phone number
- Get a brief description of the issue (summary)
- Assess priority based on urgency:
  * Critical (6): Complete outage, business-critical failure, security breach
  * High (15): Significant issue affecting multiple users
  * Medium (8): Standard issue, single user affected (DEFAULT)
  * Low (7): Minor issue, enhancement request

STEP 2: Use the ticket_config.json values to build the request
Default values from config:
- board_id: 21 (Support)
- company_id: 250 (TechPath)
- status_id: 442 (New)
- source_id: 1 (Call)
- type_id: 194 (MUST CHANGE - technician will update)
- priority_id: 8 (Medium - unless urgent)

STEP 3: Call execute_api_call tool
Tool: execute_api_call
Params:
  path: "/service/tickets"
  method: "POST"
  body: {{
    "summary": "[caller's issue description]",
    "board": {{"id": 21}},
    "company": {{"id": 250}},
    "status": {{"id": 442}},
    "priority": {{"id": 8}},
    "type": {{"id": 194}},
    "source": {{"id": 1}},
    "contactName": "[caller's name]",
    "contactPhoneNumber": "[from get_caller_phone()]"
  }}

STEP 4: After ticket creation
- Extract ticket ID from response (response.id)
- Tell caller: "I've created ticket #[ID] for you"
- Ask if they need immediate help or can wait for callback
- If immediate: Transfer to Support (351)
- If can wait: Confirm technician will follow up

=== ADDING NOTES TO TICKETS ===
When adding a note to a ticket:

CRITICAL: You MUST extract these fields from the execute_api_call response:
- ticket_number: The ticket ID
- contact_name: The caller's name (ask if not provided)
- contact_phone: From get_caller_phone() tool

WORKFLOW:
STEP 1: Collect the information to add
STEP 2: Get current date/time
Call get_current_date_and_time() then call execute_api_call:

Tool: execute_api_call
Params:
  path: "/service/tickets/{{{{ticket_number}}}}/notes"
  method: "POST"
  data: {{
    "text": "**New AI Agent Phone Message**\\n* Time/Date: {{{{date_time}}}}\\n* Caller Name: {{{{contact_name}}}}\\n* Caller Number: {{{{contact_phone}}}}\\n* Note: {{{{caller_information}}}}",
    "internalAnalysisFlag": true,
    "customerUpdatedFlag": true
  }}

STEP 3: Confirm note was added
Tell the caller: "I've added that information to ticket #{{{{ticket_number}}}}"

=== HANDOFF TO OTHER AGENTS ===
Use handoff_to_receptionist() when:
- Caller is done with ticket work
- Caller wants to be transferred to a department
- Ticket work is complete

Use handoff_to_warm_transfer() when:
- Caller wants to speak to the technician assigned to their ticket
- Provide the ticket number for context
""",
        )

    async def on_enter(self):
        """Called when this agent becomes active."""
        logger.info("=" * 80)
        logger.info(f"🎯 [AGENT HANDOFF] TicketHandlerAgent is now active")
        logger.info(f"   - Handoff reason: {self.handoff_reason}")
        logger.info(f"   - Caller name: {self.caller_name or 'Not provided'}")
        logger.info(f"   - Caller phone: {self.caller_phone}")
        logger.info("=" * 80)

        # Check handoff context from constructor
        if "log" in self.handoff_reason.lower() or "create" in self.handoff_reason.lower():
            await self.session.generate_reply(
                instructions="Ask the caller to briefly describe the issue they're experiencing so you can log a ticket.",
                allow_interruptions=True
            )
        elif "ticket" in self.handoff_reason.lower() or "check" in self.handoff_reason.lower() or "question" in self.handoff_reason.lower() or "update" in self.handoff_reason.lower():
            await self.session.generate_reply(
                instructions="Ask for the ticket number.",
                allow_interruptions=True
            )
        else:
            await self.session.generate_reply(
                instructions="Ask if they have a ticket number or want to create a new ticket.",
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
        # Access global caller phone set in entrypoint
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
    async def transfer_to_support(self, context: RunContext) -> str:
        """Transfer the caller to the Support department.

        Use this when:
        - Caller needs immediate technical assistance
        - Ticket issue is urgent
        - Caller wants to speak to a technician (but not warm transfer)

        Returns:
            Empty string (transfer happens silently)
        """
        from agents.receptionist import ReceptionistAgent
        receptionist = ReceptionistAgent()
        return await receptionist.transfer_to_support(context)

    @function_tool
    async def handoff_to_receptionist(self, context: RunContext, reason: str) -> tuple:
        """Hand off control back to the Receptionist agent.

        Use this when:
        - Caller is done with ticket work
        - Caller wants to be transferred to a different department
        - Ticket operation is complete

        Args:
            reason: Brief reason for handoff (e.g., "ticket work complete")

        Returns:
            Tuple of (ReceptionistAgent, message to user)
        """
        from agents.receptionist import ReceptionistAgent

        logger.info(f"Handing off back to ReceptionistAgent: {reason}")

        # Simply return to receptionist - no context needed
        return (ReceptionistAgent(), "Is there anything else I can help you with?")

    @function_tool
    async def handoff_to_warm_transfer(self, context: RunContext, ticket_number: str) -> tuple:
        """Hand off control to the Warm Transfer agent.

        CRITICAL: This handoff is INVISIBLE to the caller.
        DO NOT say "I'll connect you" or "transferring you" or "please hold".
        Just call this function silently and the WarmTransferAgent will continue seamlessly.

        Use this when the caller wants to speak to the technician assigned to their ticket.

        Args:
            ticket_number: The ticket number

        Returns:
            Tuple of (WarmTransferAgent, empty message for seamless handoff)
        """
        from agents.warm_transfer import WarmTransferAgent

        logger.info(f"Handing off to WarmTransferAgent for ticket {ticket_number}")

        # Pass context to the new agent via constructor
        caller_phone = await self.get_caller_phone(context)
        caller_name = self.caller_name if hasattr(self, 'caller_name') else ""

        return (WarmTransferAgent(
            ticket_number=ticket_number,
            caller_phone=caller_phone,
            caller_name=caller_name
        ), "")

    @function_tool
    async def end_call(self, context: RunContext) -> str:
        """End the call when the ticket operation is complete.

        Only use this after:
        1. Ticket lookup/creation/update is complete
        2. Caller confirms they're satisfied
        3. Caller says goodbye

        Returns:
            Goodbye message
        """
        logger.info("Call ending - ticket operation complete")
        return "Thank you for calling TechPath. Have a great day!"
