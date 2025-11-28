"""
TechPath PBX Voice Agent - Main Entry Point

This module serves as the main entry point for the TechPath PBX voice agent system.
It initializes the agent session and starts the receptionist agent.
"""

from dotenv import load_dotenv
from livekit import rtc, agents
from livekit.agents import (
    AgentSession,
    JobContext,
    JobProcess,
    RoomOutputOptions,
    WorkerOptions,
    WorkerType,
    cli,
    mcp
)
from livekit.plugins import openai, silero
from openai.types.beta.realtime.session import TurnDetection
import logging
import os

# Import agents
from agents.receptionist import ReceptionistAgent

# Load environment variables
load_dotenv(".env")

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Suppress OpenAI Realtime API transcription errors (they don't affect functionality)
logging.getLogger("livekit.agents.llm.realtime.beta_realtime_session").setLevel(logging.ERROR)
logging.getLogger("livekit.plugins.openai.realtime").setLevel(logging.WARNING)

# Global variable to store current caller's phone number
_current_caller_phone = "Unknown"


def get_current_caller_phone() -> str:
    """Get the current caller's phone number.

    This is used by agents to access the caller's phone number
    that was extracted from the SIP participant attributes.

    Returns:
        The caller's phone number or "Unknown" if not available
    """
    global _current_caller_phone
    return _current_caller_phone


def prewarm(proc: JobProcess):
    """Prewarm function to pre-load models before agent starts.

    This improves first-call performance by loading VAD model in advance.

    Args:
        proc: The job process to store prewarmed resources
    """
    proc.userdata["vad"] = silero.VAD.load()


async def hangup_call():
    """Disconnect the call gracefully.

    This function is called when the agent wants to end the call.
    """
    job_ctx = agents.get_job_context()
    await job_ctx.room.disconnect()
    logger.info("Call disconnected")


async def entrypoint(ctx: JobContext):
    """Main entry point for the agent worker.

    This function:
    1. Waits for SIP participant and extracts caller ID
    2. Configures the voice pipeline (Realtime API + MCP)
    3. Starts the agent session with the receptionist agent
    4. Sets up event handlers for state changes

    Args:
        ctx: The job context provided by LiveKit
    """
    logger.info(f"Agent started in room: {ctx.room.name}")

    # Initialize caller phone as Unknown - will be set when participant joins
    global _current_caller_phone
    _current_caller_phone = "Unknown"

    # Get Realtime API mode from environment
    realtime_mode = os.getenv("REALTIME_MODE", "full").lower()
    logger.info(f"Realtime API mode: {realtime_mode}")

    # Configure the voice pipeline based on REALTIME_MODE
    if realtime_mode == "hybrid":
        # HYBRID MODE: Realtime API for understanding + Separate TTS for output
        # Best audio quality, slightly slower than full mode
        logger.info("Using Realtime API with separate TTS (hybrid mode)")
        session = AgentSession(
            llm=openai.realtime.RealtimeModel(
                modalities=["text"],  # Text-only mode - use separate TTS for audio output
                temperature=0.8,  # Realtime uses 0.6-1.2 range (default 0.8)
                turn_detection=TurnDetection(
                    type="server_vad",
                    threshold=0.5,  # Higher = requires louder audio
                    prefix_padding_ms=300,  # Audio before speech
                    silence_duration_ms=500,  # Silence to detect end of speech
                    create_response=True,
                    interrupt_response=True,
                ),
            ),
            # Use OpenAI TTS (same as traditional pipeline) for better telephony audio quality
            tts=openai.TTS(
                model=os.getenv("LIVEKIT_TTS_MODEL", "tts-1"),
                voice=os.getenv("LIVEKIT_TTS_VOICE", "marin"),
            ),
        )
    else:
        # FULL MODE: Realtime API handles everything (default)
        # Fastest response times, built-in TTS
        logger.info("Using Realtime API with built-in TTS (full mode)")
        session = AgentSession(
            llm=openai.realtime.RealtimeModel(
                voice=os.getenv("LIVEKIT_TTS_VOICE", "marin"),  # Options: alloy, echo, shimmer, coral, sage, verse
                temperature=0.8,  # Realtime uses 0.6-1.2 range (default 0.8)
                turn_detection=TurnDetection(
                    type="server_vad",
                    threshold=0.5,  # Higher = requires louder audio
                    prefix_padding_ms=300,  # Audio before speech
                    silence_duration_ms=500,  # Silence to detect end of speech
                    create_response=True,
                    interrupt_response=True,
                ),
            ),
            # ConnectWise MCP Server integration
            mcp_servers=[
                mcp.MCPServerHTTP(url="http://127.0.0.1:8089/mcp")
            ],
        )

    # ===== CONVERSATION LOGGING =====
    # Register event handlers BEFORE starting the session
    # This ensures we capture all events from the beginning

    @session.on("agent_state_changed")
    def on_state_changed(ev):
        """Log agent state changes."""
        logger.info(f"[STATE CHANGE] {ev.old_state} -> {ev.new_state}")

    @session.on("user_started_speaking")
    def on_user_speaking():
        """Track when user starts speaking."""
        logger.info("🎤 [USER STARTED SPEAKING]")

    @session.on("user_stopped_speaking")
    def on_user_stopped():
        """Track when user stops speaking."""
        logger.info("🎤 [USER STOPPED SPEAKING]")

    @session.on("user_speech_committed")
    def on_user_speech(ev):
        """Log what the user said (STT transcript)."""
        try:
            # Try to get transcript from alternatives
            if hasattr(ev, 'alternatives') and ev.alternatives:
                text = ev.alternatives[0].text
            elif hasattr(ev, 'text'):
                text = ev.text
            else:
                text = str(ev)
            logger.info(f"👤 [USER SAID]: {text}")
        except Exception as e:
            logger.warning(f"Could not log user speech: {e}")

    @session.on("agent_speech_committed")
    def on_agent_speech(ev):
        """Log what the agent said (TTS text)."""
        try:
            text = ev.text if hasattr(ev, 'text') else str(ev)
            logger.info(f"🤖 [AGENT SAID]: {text}")
        except Exception as e:
            logger.warning(f"Could not log agent speech: {e}")

    @session.on("agent_speech_interrupted")
    def on_agent_interrupted(ev):
        """Log when agent is interrupted."""
        try:
            text = ev.text if hasattr(ev, 'text') else str(ev)
            logger.info(f"⚠️ [AGENT INTERRUPTED]: Was saying '{text}'")
        except Exception as e:
            logger.warning(f"Could not log interruption: {e}")

    @session.on("function_calls_collected")
    def on_function_calls(ev):
        """Log tool/function calls."""
        try:
            for call in ev.function_calls:
                logger.info(f"🔧 [TOOL CALL]: {call.tool_call.function.name}({call.tool_call.function.arguments})")
        except Exception as e:
            logger.warning(f"Could not log function calls: {e}")

    @session.on("function_calls_finished")
    def on_function_finished(ev):
        """Log tool/function results."""
        try:
            for call in ev.function_calls:
                result_preview = str(call.result)[:100] + "..." if len(str(call.result)) > 100 else str(call.result)
                logger.info(f"✅ [TOOL RESULT]: {call.call_info.tool_call.function.name} -> {result_preview}")
        except Exception as e:
            logger.warning(f"Could not log function results: {e}")

    # Log all events for debugging (catch-all to see what events are actually firing)
    @session.on("*")
    def on_any_event(event_name, *args, **kwargs):
        """Log all events to help debug which events are actually firing."""
        if event_name not in ["agent_state_changed", "user_started_speaking", "user_stopped_speaking"]:
            logger.debug(f"📡 [EVENT]: {event_name}")

    # Hook into the LLM's realtime events for transcript logging
    # This accesses the OpenAI Realtime API events directly
    @session.on("llm_response_started")
    def on_llm_response_started(ev):
        """Log when LLM starts generating a response."""
        logger.debug("🧠 [LLM] Response generation started")

    @session.on("llm_response_completed")
    def on_llm_response_completed(ev):
        """Log completed LLM response with text."""
        try:
            # Try to extract the response text
            if hasattr(ev, 'response') and hasattr(ev.response, 'output'):
                for item in ev.response.output:
                    if hasattr(item, 'text') and item.text:
                        logger.info(f"🤖 [AGENT SAID]: {item.text}")
            elif hasattr(ev, 'text'):
                logger.info(f"🤖 [AGENT SAID]: {ev.text}")
        except Exception as e:
            logger.debug(f"Could not extract LLM response text: {e}")

    @session.on("user_transcript_committed")
    def on_user_transcript(ev):
        """Log user transcript when committed."""
        try:
            if hasattr(ev, 'transcript'):
                logger.info(f"👤 [USER SAID]: {ev.transcript}")
            elif hasattr(ev, 'text'):
                logger.info(f"👤 [USER SAID]: {ev.text}")
        except Exception as e:
            logger.debug(f"Could not log user transcript: {e}")

    # Set up room event handlers to capture caller phone when participant joins
    @ctx.room.on("participant_connected")
    def on_participant_connected(participant: rtc.RemoteParticipant):
        """Capture caller phone number when SIP participant joins."""
        global _current_caller_phone
        if participant.kind == rtc.ParticipantKind.PARTICIPANT_KIND_SIP:
            phone = participant.attributes.get('sip.phoneNumber', 'Unknown')
            _current_caller_phone = phone
            logger.info(f"✅ SIP participant connected - Caller phone: {phone}")

    # Start the session with the receptionist agent (main entry point)
    await session.start(
        room=ctx.room,
        agent=ReceptionistAgent(),
        room_output_options=RoomOutputOptions(transcription_enabled=True),
    )


if __name__ == "__main__":
    cli.run_app(
        WorkerOptions(
            entrypoint_fnc=entrypoint,
            prewarm_fnc=prewarm,
            worker_type=WorkerType.ROOM,
            agent_name=os.getenv("AGENT_NAME", "*"),
        )
    )
