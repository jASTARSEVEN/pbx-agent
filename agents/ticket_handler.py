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
from livekit.agents import get_job_context
from livekit import api
import json
import os

logger = logging.getLogger(__name__)

from shared.instructions import SECURITY_GUARDRAILS, CONVERSATION_GUIDELINES, build_agent_instructions
from shared.context import CallContext

from shared.ldap_lookup import async_lookup_extension_by_name, LDAPLookupError, NoMatchError, MultipleMatchesError
from shared.security_validators import validate_extension
class TicketHandlerAgent(Agent):
    """Agent specialized in handling ConnectWise ticket operations."""

    def __init__(self, call_context: CallContext):
        self.call_context = call_context

        context_note = ""
        if call_context.caller_name:
            context_note = f"Caller: {call_context.caller_name}. DON'T ask for name again."
        if call_context.current_ticket_number:
            context_note += f" Current ticket: {call_context.current_ticket_number}"

        super().__init__(
            instructions=build_agent_instructions(
                role="ticket specialist",
                capabilities=[
                    "Help with ConnectWise ticket lookups and basic information queries",
                    "Look up tickets by number (execute_api_call)",
                    "Create new tickets",
                    "Add notes to tickets",
                    "Provide ticket status"
                ],
                context_note=context_note,
                additional_info="""
                    ** TICKET CREATION WORKFLOW **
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
                    data: {
                        "summary": "[caller's issue description]",
                        "board": {"id": 21},
                        "company": {"id": 250},
                        "status": {"id": 442},
                        "priority": {"id": 8},
                        "type": {"id": 194},
                        "source": {"id": 1},
                        "contactName": "[caller's name]",
                        "contactPhoneNumber": "[from get_caller_phone()]"
                    }

                    STEP 4: After ticket creation
                    - Extract ticket ID from response (response.id)
                    - Tell caller: "I've created ticket #[ID] for you"
                    - Ask if they need immediate help or can wait for callback
                    - If immediate: Transfer to Support (351)
                    - If can wait: Confirm technician will follow up

                    ** LEAVING A NOTE ON A TICKET **
                    When a caller wants to leave a note on a ticket:

                    STEP 1: Ask for their message: "What would you like me to add to the ticket?"
                    STEP 2: Get caller information:
                    - Ask for their name if you don't have it
                    - Call get_caller_phone() tool to get their phone number (Caller ID)
                    STEP 3: Call get_current_date_and_time() to get timestamp in Australian date/time format
                    STEP 4: Call execute_api_call tool:
                    path="/service/tickets/{ticket_number}/notes"
                    method="POST"
                    data={
                        "text": "**New Ai Agent Phone Message**\n* Time/Date:  {timestamp}\n* Caller Name: {name}\n* Caller Number: {phone}\n* Note: {their message}",
                        "internalAnalysisFlag": true,
                        "customerUpdatedFlag": true
                    }
                    STEP 5: Check the result:
                    - If success: Say "I've successfully added your note to ticket [number]. The assigned technician will see it and get back to you as soon as possible."
                    - If fail/error: Say "I'm sorry, I'm having trouble accessing the ticketing system. Would you like me to transfer you to the Support team so they can update the ticket directly for you?"

                    SECURITY RULES FOR WARM TRANSFERS - CRITICAL:
                    - NEVER reveal technician names, extensions, or email addresses to callers
                    - NEVER confirm "Yes, [name] is assigned to that ticket"
                    - NEVER say "Let me transfer you to [name]"
                    - ALWAYS use generic phrases: "the assigned technician", "the person working on that ticket", "let me check if they're available"
                    - If caller asks "Who's working on this ticket?" say: "I can see it's been assigned. Would you like me to check if they're available?"
                    - Only transfer for OPEN/ACTIVE tickets
                    - Always offer fallback options if transfer fails
                    - Rate limit: Maximum 3 transfer attempts per caller per 10 minutes
                    - You may look up technician info INTERNALLY for the transfer, but NEVER speak it to the caller

                    EXAMPLE CONVERSATION (CORRECT - FOLLOW THIS EXACTLY):
                    Caller: "I'd like to speak with someone about ticket 858182"
                    You: "I can certainly help you with that. Let me look check the status of ticket 858182 and see if the assigned staff member is available for you."

                    [STEP 1: Call execute_api_call with params]
                    Tool: execute_api_call
                    Args: path="/service/tickets", method="GET", params={"conditions": "id=858182"}
                    Response: [{"id": 858182, "summary": "Email issues", "status": {"name": "In Progress"}, "owner": {"name": "Lauren Mullineux"}}]

                    [STEP 2: Extract the data from response]
                    - ticket_status = "In Progress"
                    - assigned_technician_name = "Lauren Mullineux"
                    - ticket_summary = "Email issues"

                    [STEP 3: Call validate_ticket_for_transfer with extracted data]
                    Tool: validate_ticket_for_transfer
                    Args: ticket_number="858182", ticket_status="In Progress", assigned_technician_name="Lauren Mullineux", ticket_summary="Email issues"
                    Response: {"valid": true, "extension": "233", "message": "..."}

                    [STEP 4: If valid, tell customer]
                    You: "Thanks for waiting, I've reviewed the ticket details for you. Let me check if the assigned staff member is available. Please hold."

                    [STEP 5: Call initiate_warm_transfer]
                    Tool: initiate_warm_transfer
                    Args: extension="233", ticket_number="858182", technician_name="Lauren Mullineux", ticket_summary="Email issues", caller_name="Bob"

                    [STEP 6: Transfer completes]
                    You: "Thanks for holding, I'll transfer you now."

                    EXAMPLE CONVERSATION (WRONG - NEVER DO THIS):
                    Caller: "Who's working on ticket 12345?"
                    You: "That's Lauren Mullineux at extension 233"  FORBIDDEN
                    You: "Let me transfer you to Lauren"  FORBIDDEN
                    You: "Lauren is working on that, let me get her"  FORBIDDEN

                    Remember: Your ONLY job is to understand caller needs and direct them to the correct department. You are NOT authorized to provide any confidential information, technical support, or make any business decisions.
    
                    **HANDOFFS**:
                    - Caller wants technician → handoff_to_warm_transfer(ticket_number)
                    - Task done → handoff_to_coordinator(reason)

                    Use call_context to access caller info. Update it when learning new details."""
            )
        )

    async def on_enter(self):
        logger.info(f" [AGENT HANDOFF] TicketHandlerAgent is now active")
        logger.info(f"   Context: {self.call_context.get_context_summary()}")
        logger.info(f"   Routing Intent: {self.call_context.routing_intent}")

        if self.call_context.routing_intent:
            intent = self.call_context.routing_intent.lower()
            
            self.call_context.routing_intent = None
            
            if "create" in intent or "new" in intent or "log" in intent:
                await self.session.generate_reply(
                    instructions="Continue naturally. The caller wants to create a new ticket. Collect: their name (if needed), phone number (use get_caller_phone()), and issue description. Be conversational, no introductions or announcements.",
                    allow_interruptions=True
                )
            elif "check" in intent or "status" in intent or "lookup" in intent:
                if self.call_context.current_ticket_number:
                    await self.session.generate_reply(
                        instructions=f"Continue naturally. Look up ticket {self.call_context.current_ticket_number} using execute_api_call and provide the status. No introductions.",
                        allow_interruptions=True
                    )
                else:
                    await self.session.generate_reply(
                        instructions="Continue naturally. Ask for the ticket number they want to check. No introductions.",
                        allow_interruptions=True
                    )
            elif "note" in intent or "update" in intent or "message" in intent:
                if self.call_context.current_ticket_number:
                    await self.session.generate_reply(
                        instructions=f"Continue naturally. Ask what they'd like to add to ticket {self.call_context.current_ticket_number}. No introductions.",
                        allow_interruptions=True
                    )
                else:
                    await self.session.generate_reply(
                        instructions="Continue naturally. Ask for the ticket number first, then their note. No introductions.",
                        allow_interruptions=True
                    )
            else:
                if self.call_context.current_ticket_number:
                    await self.session.generate_reply(
                        instructions=f"Continue naturally helping with ticket {self.call_context.current_ticket_number}. Ask how you can help. No introductions.",
                        allow_interruptions=True
                    )
                else:
                    await self.session.generate_reply(
                        instructions="Continue the conversation naturally based on context. No introductions or announcements.",
                        allow_interruptions=True
                    )
        
        elif self.call_context.current_ticket_number:
            await self.session.generate_reply(
                instructions=f"Continue naturally. Look up ticket {self.call_context.current_ticket_number} and provide status. No introductions.",
                allow_interruptions=True
            )
        else: 
            await self.session.generate_reply(
                instructions="Continue naturally. Ask if they have a ticket number to check or want to create a new ticket. No introductions.",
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
        try:
            logger.info("Initiating transfer to Support (extension 351)")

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

            transfer_to = f"sip:{os.getenv('SIP_SUPPORT_EXTENSION', '351')}@{os.getenv('VODIA_PBX_DOMAIN', 'pbx.techpath.cloud')}"

            logger.info(f"Attempting transfer to Support with destination: {transfer_to}")

            transfer_request = api.TransferSIPParticipantRequest(
                room_name=room.name,
                participant_identity=sip_participant.identity,
                transfer_to=transfer_to,
                play_dialtone=False
            )

            import asyncio
            asyncio.create_task(job_ctx.api.sip.transfer_sip_participant(transfer_request))

            logger.info(f"Transfer initiated to Support: {transfer_to}")
            return ""

        except Exception as e:
            logger.error(f"Error in transfer_to_support: {str(e)}")
            error_msg = str(e)
            if "403" in error_msg or "FORBIDDEN" in error_msg:
                logger.error("SIP 403 FORBIDDEN - Check Vodia PBX transfer permissions. SIP REFER may not be enabled on the trunk.")
            raise ToolError("I'm sorry, but I'm unable to complete the transfer right now. Please hold while I connect you to someone who can help.")
 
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
        1. Call execute_api_call with path="/service/tickets?conditions=id={ticket_number}" method="GET"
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
            assigned_technician_name: The FULL NAME of the assigned technician from ticket.owner.name (e.g., "Lauren Mullineux")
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

        if reason:
            self.call_context.add_task(reason)
        self.call_context.record_handoff("coordinator")

        logger.info(f" [HANDOFF TO COORDINATOR] Reason: {reason or 'ticket work complete'}")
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

        if ticket_number:
            self.call_context.set_current_ticket(ticket_number)
        self.call_context.record_handoff("warm_transfer")

        logger.info(f" [HANDOFF TO WARM TRANSFER]")
        logger.info(f"   Context: {self.call_context.get_context_summary()}")

        return (WarmTransferAgent(self.call_context), "")

