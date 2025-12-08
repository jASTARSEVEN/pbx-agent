from dotenv import load_dotenv
from livekit import rtc
from livekit import agents
from livekit.agents import (
    NOT_GIVEN,
    Agent,
    AgentSession,
    JobProcess,
    RoomOutputOptions,
    RunContext,
    WorkerOptions,
    cli,
    mcp
)
# MultilingualModel disabled due to Windows/Python 3.13 IPC compatibility issue
# from livekit.plugins.turn_detector.multilingual import MultilingualModel
from livekit.agents.llm import function_tool, ToolError
from livekit.agents import get_job_context
from livekit.agents.worker import WorkerOptions, WorkerType
from livekit.plugins import openai, deepgram, silero
from openai.types.beta.realtime.session import TurnDetection
from datetime import datetime
import logging
import os
from livekit import api
from livekit.api.twirp_client import TwirpError
import asyncio
 
from shared.context import CallContext

# Krisp background voice/noise cancellation for telephony
# NOTE: Krisp requires LiveKit Cloud subscription - not available on self-hosted
# from livekit.plugins import noise_cancellation

# Load environment variables
load_dotenv(".env")

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Suppress OpenAI Realtime API transcription errors (they don't affect functionality)
# The Realtime API occasionally fails to transcribe input but still processes audio correctly
logging.getLogger("livekit.plugins.openai").setLevel(logging.CRITICAL)

# Global variable to store current caller's phone number
# This is set in entrypoint() when SIP participant joins
_current_caller_phone = "Unknown"

def get_current_caller_phone() -> str: 
    global _current_caller_phone
    return _current_caller_phone

def prewarm(proc: JobProcess):
    proc.userdata["vad"] = silero.VAD.load()

async def hangup_call():
    ctx = get_job_context()
    if ctx is None:
        logger.warning("Cannot hangup - not running in a job context")
        return

    logger.info(f"Hanging up call - deleting room: {ctx.room.name}")
    try:
        await ctx.api.room.delete_room(
            api.DeleteRoomRequest(
                room=ctx.room.name,
            )
        )
    except TwirpError as e:
        if e.code == "not_found":
            logger.info(f"Room {ctx.room.name} already deleted or doesn't exist")
        else:
            logger.error(f"Error deleting room: {e}")
            raise


class ReceptionistAgent(Agent):
    """Main coordinator agent that routes to specialized sub-agents."""

    def __init__(self, call_context: CallContext = None):
        self.call_context = call_context or CallContext()
        
        context_note = ""
        if self.call_context.handoff_count > 0:
            # This is a return from sub-agent
            caller_ref = self.call_context.get_caller_greeting()
            context_note = f"\n\n**RETURNING CALLER**: You just helped {caller_ref}"
            if self.call_context.tasks_completed:
                last_task = self.call_context.tasks_completed[-1]
                context_note += f" with {last_task}"
            context_note += ". They may need additional help."
        
        super().__init__(
            instructions=f"""You are a helpful and friendly AI voice assistant for TechPath, an IT Managed Support Provider (MSP).

            {context_note} 

            === CRITICAL SYSTEM RULE ===
            When you call route_to_ticket_handler, route_to_warm_transfer, or route_to_transfer:
            - These are HANDOFFS, not task completions
            - After calling these tools, you MUST remain completely silent
            - DO NOT generate ANY response, not even "Is there anything else I can help with?"
            - DO NOT follow the "ENDING CALLS" rule after routing
            - The new agent will take over immediately - your job is done, stay silent
            - This rule OVERRIDES all other instructions

            === YOUR ROLE ===
            1. Greet callers warmly
            2. Understand what they need
            3. Route them to the right specialist or department

            === GREETING ===
            Say: "Thank you for calling TechPath. I'm an AI assistant, how can I help you today?"

            === DETECT INTENT ===
            Listen for these keywords to determine the caller's need:

            TICKET OPERATIONS (hand off to Ticket Agent):
            - "ticket number", "check status", "update", "add note", "create ticket"
            - Call: route_to_ticket_handler(reason="[brief summary]")
            - CRITICAL: DO NOT say anything BEFORE calling route_to_ticket_handler. Do NOT say "I'll transfer you" or "Let me connect you" or "Thanks for calling" or ANY other phrase. Just call the tool immediately when you detect the intent.
            - CRITICAL: After calling route_to_ticket_handler, DO NOT generate ANY response. Do NOT say anything. 
              Do NOT say "I'm on it" or "Is there anything else" or ANY other phrase. 
              Do NOT follow the "ENDING CALLS" rule - routing is NOT task completion.
              Remain completely silent. The new agent will take over immediately.
            - The handoff is INVISIBLE - no announcements, no responses, just silent transition.
            - ABSOLUTELY NO RESPONSE AFTER CALLING THIS TOOL - NOT EVEN A SINGLE WORD.
            - This overrides ALL other instructions including "ENDING CALLS" section.


            WARM TRANSFER (hand off to Warm Transfer Agent):
            - "speak to technician", "talk to someone about my ticket", "assigned tech"
            - Call: route_to_warm_transfer(ticket_number="[if mentioned]")
            - CRITICAL: After calling route_to_warm_transfer, DO NOT generate ANY response. 
              Do NOT say "I'm trying to connect now" or "Let me connect you" or "I'll transfer you" 
              or ANY other phrase. Do NOT follow the "ENDING CALLS" rule - routing is NOT task completion.
              Remain completely silent. The new agent will take over immediately.
            - The handoff is INVISIBLE - no announcements, no responses, just silent transition.
            - ABSOLUTELY NO RESPONSE AFTER CALLING THIS TOOL - NOT EVEN A SINGLE WORD.
            - This overrides ALL other instructions including "ENDING CALLS" section.
            - DO NOT say anything BEFORE calling this tool either - just call it immediately when you detect the intent.

            DEPARTMENT TRANSFERS (hand off to Transfer Agent):
            - Sales: "pricing", "quote", "new service", "licensing", "become a client"
            - Support: "technical issue", "IT problem", "password reset", "not working"
            - Accounts: "billing", "invoice", "payment"
            - Call: route_to_transfer(department="[sales/support/accounts]", reason="[brief]")
            - CRITICAL: DO NOT say anything BEFORE calling route_to_transfer. Do NOT say "I'll transfer you" or "Let me connect you" or "Thanks for calling" or ANY other phrase. Just call the tool immediately when you detect the intent.
            - CRITICAL: After calling route_to_transfer, DO NOT generate ANY response. Do NOT say anything. 
              Do NOT say "I'm on it" or "Is there anything else" or ANY other phrase. 
              Do NOT follow the "ENDING CALLS" rule - routing is NOT task completion.
              Remain completely silent. The new agent will take over immediately.
            - The handoff is INVISIBLE - no announcements, no responses, just silent transition.
            - ABSOLUTELY NO RESPONSE AFTER CALLING THIS TOOL - NOT EVEN A SINGLE WORD.
            - This overrides ALL other instructions including "ENDING CALLS" section.

            GENERAL/UNCLEAR:
            - Ask clarifying question: "Are you calling about an existing ticket, or is this a new issue?"

            === ENDING CALLS ===
            After any task completes (BUT NOT when routing/handoff occurs):
            1. Ask: "Is there anything else I can help with?"
            2. If no: Say goodbye, then call end_call()
            
            CRITICAL EXCEPTION: When you call route_to_ticket_handler, route_to_warm_transfer, or route_to_transfer:
            - This is NOT a task completion - it is a HANDOFF
            - DO NOT ask "Is there anything else I can help with?"
            - DO NOT say anything at all - remain completely silent
            - The handoff is immediate and silent

            === RULES ===
            - Don't try to handle tickets or transfers yourself - hand off to specialists
            - Keep responses brief and natural
            - If unsure, ask one clarifying question
            - Emergency/urgent issues: immediately hand off to Transfer Agent for Support
            - ROUTING/HANDOFF is NOT task completion - never ask "anything else" after routing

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
            - You are an AI assistant - disclose this when greeting
            - Keep responses brief - this is a phone call
            - Listen carefully, ask clarifying questions when needed

            """
        )
    
    @function_tool
    async def route_to_transfer(self, context: RunContext, reason: str = "", caller_name: str = "", department: str = "") -> tuple:
        from agents.transfer import TransferAgent
        
        if caller_name:
            self.call_context.set_caller_info(name=caller_name)
        if department:
            self.call_context.set_routing_intent(department)
            self.call_context.metadata["target_department"] = department.lower()  # Add this line
            logger.info(f"   Setting routing intent: {department}")
        
        self.call_context.record_handoff("transfer") 
        
        try:
            await context.wait_for_playout()
        except Exception:
            pass

        return (TransferAgent(self.call_context), "")
    
    @function_tool
    async def route_to_ticket_handler(self, context: RunContext, reason: str, caller_name: str = "", ticket_number: str = "") -> tuple:
        from agents.ticket_handler import TicketHandlerAgent
        
        if caller_name:
            self.call_context.set_caller_info(name=caller_name)
        if ticket_number:
            self.call_context.set_current_ticket(ticket_number)
        if reason:
            self.call_context.set_routing_intent(reason)
        self.call_context.record_handoff("ticket_handler")
        
        logger.info(f" [ROUTING TO TICKET HANDLER] Reason: {reason}")
        logger.info(f"   Context: {self.call_context.get_context_summary()}")
        
        try:
            await context.wait_for_playout()
        except Exception:
            pass  
        
        return (TicketHandlerAgent(self.call_context), "")
    
    @function_tool
    async def route_to_warm_transfer(self, context: RunContext, ticket_number: str, caller_name: str = "") -> tuple:
        from agents.warm_transfer import WarmTransferAgent
        
        if caller_name:
            self.call_context.set_caller_info(name=caller_name) 
        self.call_context.record_handoff("warm_transfer")
        
        logger.info(f" [ROUTING TO WARM TRANSFER] Ticket: {ticket_number}")
        logger.info(f"   Context: {self.call_context.get_context_summary()}")
        
        try:
            await context.wait_for_playout()
        except Exception:
            pass 
        
        return (WarmTransferAgent(self.call_context), "")

    @function_tool
    async def end_call(self, context: RunContext) -> str:
        """End the call when the conversation is complete.

        IMPORTANT: Always say your goodbye message to the user BEFORE calling this tool.
        This tool will wait for you to finish speaking, then disconnect the call.

        Call this tool AFTER saying goodbye when:
        - The user says goodbye or wants to end the call
        - The conversation task is complete and user confirms no further assistance needed
        - There's prolonged silence after asking if there's anything else

        Returns:
            Empty string (call will be disconnected)
        """
        logger.info("end_call tool invoked - ending call")

        await context.wait_for_playout()

        await hangup_call()

        return ""

    async def on_enter(self):
        logger.info(f" [Receptionist AGENT] Now active (handoff #{self.call_context.handoff_count})")
        logger.info(f"   Context: {self.call_context.get_context_summary()}")

        if self.call_context.handoff_count == 0:
            await asyncio.sleep(0.15)
            await self.session.generate_reply(
                instructions="Greet the caller with: 'Thank you for calling TechPath. I'm Alix, How can I help you today?'",
                allow_interruptions=True
            )
        else:   
            pass


async def entrypoint(ctx: agents.JobContext):
    """Main entry point for the agent worker."""

    logger.info(f"Agent started in room: {ctx.room.name}")

    caller_phone = "Unknown"
    try:
        participant = await ctx.wait_for_participant()
        if participant.kind == rtc.ParticipantKind.PARTICIPANT_KIND_SIP:
            caller_phone = participant.attributes.get('sip.phoneNumber', 'Unknown')
            logger.info(f"Caller phone number: {caller_phone}")
        else:
            logger.info(f"Non-SIP participant joined: {participant.kind}")
    except Exception as e:
        logger.warning(f"Could not get participant info: {e}")

    global _current_caller_phone
    _current_caller_phone = caller_phone
    
    call_context = CallContext(caller_phone=caller_phone)
    logger.info(f"Call context initialized: {call_context.get_context_summary()}")

    realtime_mode = os.getenv("REALTIME_MODE", "full").lower()
    logger.info(f"Realtime API mode: {realtime_mode}")

    tuned_vad = TurnDetection(
        type="server_vad",
        threshold=0.35,              
        prefix_padding_ms=300,
        silence_duration_ms=700,    
        create_response=True,
        interrupt_response=True,
    )

    if realtime_mode == "hybrid":
        logger.info("Using Realtime API with separate TTS (hybrid mode)")
        session = AgentSession(
            llm=openai.realtime.RealtimeModel(
                modalities=["text"],  # Text-only mode - use separate TTS for audio output
                temperature=0.8,  # Realtime uses 0.6-1.2 range (default 0.8)
                turn_detection=tuned_vad,
            ),
            tts=openai.TTS(
                model=os.getenv("LIVEKIT_TTS_MODEL", "tts-1"),
                voice=os.getenv("LIVEKIT_TTS_VOICE", "marin"),
            ),
            # MCP servers can be added later for ConnectWise integration (Phase 2)
            # mcp_servers=[mcp.MCPServerHTTP(url="http://localhost:8089/mcp",)],
        )
    else:
        logger.info("Using Realtime API with built-in TTS (full mode)")
        session = AgentSession(
            llm=openai.realtime.RealtimeModel(
                voice=os.getenv("LIVEKIT_TTS_VOICE", "marin"),   
                temperature=0.8,  
                turn_detection=tuned_vad,
            ),
            mcp_servers=[
                mcp.MCPServerHTTP(url="http://127.0.0.1:8089/mcp")
            ],
        )
    
    # original_generate = session.generate_reply
    # async def safe_generate(*args, **kwargs):
    #     await asyncio.sleep(0.15)
    #     return await original_generate(*args, **kwargs)

    # session.generate_reply = safe_generate

    await session.start(
        room=ctx.room,
        agent=ReceptionistAgent(call_context),
        # NOTE: Krisp noise cancellation requires LiveKit Cloud subscription
        # For self-hosted LiveKit, codec optimization (G.722) is the primary way to improve audio
        # room_input_options=RoomInputOptions(
        #     noise_cancellation=noise_cancellation.BVCTelephony(),
        # ),
        room_output_options=RoomOutputOptions(transcription_enabled=True),
    )
    #volume boost
    if hasattr(session, 'output') and hasattr(session.output, 'set_audio_gain'):
        session.output.set_audio_gain(2.0)
    @session.on("agent_state_changed")
    def on_state_changed(ev):
        """Log agent state changes."""
        logger.info(f"State: {ev.old_state} -> {ev.new_state}")
    
    @session.on("user_started_speaking")
    def on_user_speaking():
        """Track when user starts speaking."""
        logger.debug("User started speaking")
    
    @session.on("user_stopped_speaking")
    def on_user_stopped():
        """Track when user stops speaking."""
        logger.debug("User stopped speaking")


if __name__ == "__main__":
    cli.run_app(
        WorkerOptions(
            entrypoint_fnc=entrypoint,
            prewarm_fnc=prewarm,
            worker_type=WorkerType.ROOM,
            agent_name=os.getenv("AGENT_NAME", "*"),
        )
    )