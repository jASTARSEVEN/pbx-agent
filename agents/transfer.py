from livekit.agents import Agent, RunContext, function_tool, ToolError, get_job_context
from livekit import api
import logging
import os
import asyncio
from typing import Literal

logger = logging.getLogger(__name__)

from shared.instructions import SECURITY_GUARDRAILS, build_agent_instructions
from shared.context import CallContext

DEPARTMENT_EXTENSIONS = {
    "sales": os.getenv("SIP_SALES_EXTENSION", "301"),
    "support": os.getenv("SIP_SUPPORT_EXTENSION", "351"),
    "accounts": os.getenv("SIP_ACCOUNTS_EXTENSION", "302"),
}

class TransferAgent(Agent):
    def __init__(self, call_context: CallContext):
        self.call_context = call_context
        
        context_note = ""
        if call_context.caller_name:
            context_note = f"Caller is {call_context.caller_name}"
        
        super().__init__(
            instructions=f"""  
                    You are handling a department transfer for TechPath.

                    {context_note}

                    === YOUR ROLE ===
                    Transfer the caller to the appropriate department.

                    === DEPARTMENTS ===
                    - Sales : New services, quotes, pricing, licensing
                    - Support : Technical issues, IT problems, troubleshooting
                    - Accounts : Billing, invoices, payments

                    === WORKFLOW ===
                    1. Call the transfer function: transfer_to_department(department="[sales/support/accounts]")
                    2. The transfer happens silently - don't say anything after calling the function

                    === RULES ===
                    - Always confirm before transferring
                    - If caller changes their mind, hand back to receptionist
                    - If transfer fails, apologize and offer to try again or take a message
                    - Keep it brief - confirm and transfer, that's it 

                   === RETURNING TO RECEPTIONIST ===
                    When calling return_to_receptionist:
                    - DO NOT say goodbye or any farewell message
                    - DO NOT say "Thank you for calling TechPath" or similar phrases
                    - Just call return_to_receptionist(reason="[reason]") silently
                    - The ReceptionistAgent will handle ending the call """
        )

    async def on_enter(self): 
        logger.info("TransferAgent entered")
        
        target = self.call_context.metadata.get("target_department")
        
        if not target and self.call_context.routing_intent:
            intent = self.call_context.routing_intent.lower().strip()
            if intent in ["sales", "support", "accounts"]:
                target = intent
            elif "sales" in intent or "pricing" in intent or "quote" in intent:
                target = "sales"
            elif "support" in intent or "technical" in intent or "it problem" in intent:
                target = "support"
            elif "accounts" in intent or "billing" in intent or "invoice" in intent or "payment" in intent:
                target = "accounts"
        
        if target:
            dept_name = target.capitalize()
            await self.session.generate_reply(
                instructions=f"call transfer_to_department(department='{target}')",
                allow_interruptions=True
            )
        else:
            await self.session.generate_reply(
                instructions="Ask which department they need: Sales, Support, or Accounts?",
                allow_interruptions=True
            )

    @function_tool
    async def transfer_to_department(self, context: RunContext, department: Literal["sales", "support", "accounts"] ) -> str:
        try:
            extension = DEPARTMENT_EXTENSIONS.get(department)
            if not extension:
                raise ToolError(f"Unknown department: {department}")
            
            logger.info(f"Transferring to {department} (extension {extension})")
            
            job_ctx = get_job_context()
            room = job_ctx.room
            
            self.call_context.add_key_point(f"Transferred to {department}")
            
            await self._execute_transfer(extension)
            
            return ""   
            
        except Exception as e:
            logger.error(f"Transfer failed: {e}")
            raise ToolError(
                "I'm having trouble completing that transfer. "
                "Would you like me to try again?"
            )
 
    async def _execute_transfer(self, extension: str) -> str: 
        try:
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

            transfer_request = api.TransferSIPParticipantRequest(
                room_name=room.name,
                participant_identity=sip_participant.identity,
                transfer_to=transfer_to,
                play_dialtone=False
            )

            asyncio.create_task(job_ctx.api.sip.transfer_sip_participant(transfer_request))

            return ""

        except Exception as e:
            error_msg = str(e)
            if "403" in error_msg or "FORBIDDEN" in error_msg:
                logger.error("SIP 403 FORBIDDEN - Check Vodia PBX transfer permissions")
            raise ToolError("I'm sorry, but I'm unable to complete the transfer right now. Please hold while I connect you to someone who can help.")
 
    @function_tool
    async def return_to_receptionist(self, context: RunContext, reason: str = "") -> tuple:
        from entrypoint import ReceptionistAgent
        
        if reason:
            self.call_context.add_task(reason)
        self.call_context.record_handoff("receptionist") 

        
        return (ReceptionistAgent(self.call_context), "")
