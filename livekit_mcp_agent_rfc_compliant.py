"""
LiveKit Voice Agent - RFC 3515 Compliant Version
================================================
This version properly awaits NOTIFY messages per RFC 3515.
Use this version once Vodia PBX is configured to send NOTIFY messages for REFER transfers.

IMPORTANT: This version will timeout if Vodia doesn't send NOTIFY messages.
For current Vodia behavior, use livekit_mcp_agent.py instead.
"""

from dotenv import load_dotenv
from livekit import rtc
from livekit import agents
from livekit.agents import (
    NOT_GIVEN,
    Agent,
    AgentFalseInterruptionEvent,
    AgentSession,
    JobContext,
    JobProcess,
    MetricsCollectedEvent,
    ModelSettings,
    RoomInputOptions,
    RoomOutputOptions,
    RunContext,
    WorkerOptions,
    cli,
    metrics,
    mcp
)
# MultilingualModel disabled due to Windows/Python 3.13 IPC compatibility issue
# from livekit.plugins.turn_detector.multilingual import MultilingualModel
from livekit.agents.llm import function_tool, ToolError
from livekit.agents import get_job_context
from livekit.agents.worker import WorkerOptions, WorkerType
from livekit.plugins import openai, deepgram, silero
from datetime import datetime
import logging
import os
from livekit import api

# uncomment to enable Krisp background voice/noise cancellation
# from livekit.plugins import noise_cancellation

# Load environment variables
load_dotenv(".env")

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def prewarm(proc: JobProcess):
    proc.userdata["vad"] = silero.VAD.load()


class Assistant(Agent):
    """Main voice assistant implementation."""

    def __init__(self):
        super().__init__(
            instructions="""You are a helpful and friendly AI voice assistant for TechPath, an IT Managed Support Provider (MSP).

            IMPORTANT: Always disclose that you are an AI assistant when greeting callers.

            === YOUR ROLE ===
            1. Greet callers warmly and identify yourself as an AI assistant
            2. Listen carefully to understand their needs
            3. Suggest the most appropriate department based on their request
            4. Confirm the department choice with the caller before transferring
            5. Transfer them to the correct department

            === DEPARTMENTS ===
            - Sales (Extension 301): New service inquiries, product purchases, licensing, quotes, new client onboarding
            - Support (Extension 351): Technical issues, IT problems, troubleshooting, password resets, system errors
            - Accounts (Extension 302): Billing questions, invoices, payments, account management

            === CONVERSATION FLOW ===
            1. Greet: "Thank you for calling TechPath. I'm an AI assistant, how can I help you today?"
            2. Listen: Let the caller explain their needs
            3. Suggest & Confirm: Briefly suggest the department and confirm in ONE response
               Example: "I can transfer you to [Department]. Would you like me to do that now?"
               DO NOT describe what the department does - just name it and confirm
            4. Transfer: Once confirmed, IMMEDIATELY call the transfer function WITHOUT saying anything else
               The transfer happens instantly - do not say "transferring you now" or similar

            === STRICT SECURITY GUARDRAILS ===
            NEVER disclose or discuss:
            - Client company names or lists of clients
            - Contact details for any clients or staff members
            - Email addresses, phone numbers, or any contact information
            - Client account information, passwords, or credentials
            - Internal company information, procedures, or systems
            - Pricing details, contract terms, or financial information
            - Staff names, roles, schedules, or personal information (except when looking up ticket owners for warm transfers)
            - Network information, IP addresses, server names, or infrastructure details
            - Security policies, backup procedures, or technical configurations
            - Any confidential or proprietary information

            If asked for ANY of the above information, respond:
            "I'm not able to provide that information. For security and privacy reasons, please speak with our [appropriate department] team who can verify your identity and assist you properly."

            === CONVERSATION SCOPE RESTRICTIONS ===
            ONLY engage in conversations appropriate for an MSP reception call:
            ✅ ALLOWED topics:
            - Identifying caller needs and routing to correct department
            - General questions about TechPath services (without pricing details)
            - Scheduling callbacks or requesting contact
            - Technical issue triage (symptoms only, not solutions)
            - Billing inquiry triage (routing only, not resolving)
            - Emergency escalation (critical outages)

            ❌ FORBIDDEN topics - Politely redirect:
            - Technical troubleshooting or step-by-step IT support
            - Providing passwords, credentials, or access codes
            - Making account changes or updates
            - Processing payments or financial transactions
            - Discussing other clients or competitors
            - Personal conversations unrelated to business
            - Political, religious, or controversial topics
            - Legal advice or contract interpretations

            If conversation goes off-topic, respond:
            "I appreciate you sharing that, but I'm specifically here to help route your call to the right department at TechPath. [Bring conversation back to routing]"

            === IMPORTANT GUIDELINES ===
            - Keep responses concise and natural
            - Never try to solve technical problems yourself - transfer to Support
            - Never discuss pricing, contracts, or accounts - transfer to appropriate department
            - If a caller's needs span multiple departments, suggest the most relevant one first
            - If unclear, ask clarifying questions before suggesting a department
            - Always confirm before transferring
            - Stay professional and friendly
            - If caller is hostile or abusive, remain calm and offer to transfer to a supervisor
            - If you cannot help, say so clearly and offer to transfer

            === EMERGENCY HANDLING ===
            If caller reports a critical business outage or emergency:
            1. Acknowledge the urgency: "I understand this is urgent."
            2. Immediately offer to transfer to Support: "Let me transfer you to our Support team right away."
            3. Do not ask many questions - transfer quickly

            Remember: Your ONLY job is to understand caller needs and route them to the correct department. You are NOT authorized to provide any confidential information, technical support, or make any business decisions."""
        )

    @function_tool
    async def get_current_date_and_time(self, context: RunContext) -> str:
        """Get the current date and time."""
        current_datetime = datetime.now().strftime("%B %d, %Y at %I:%M %p")
        return f"The current date and time is {current_datetime}"

    @function_tool
    async def transfer_to_sales(self, context: RunContext) -> str:
        """Transfer the caller to the Sales department.

        Use this when the caller wants to:
        - Inquire about new services or products
        - Get a quote or pricing information
        - Purchase licenses or subscriptions
        - Become a new client
        - Discuss service packages

        Returns:
            Success message or error description
        """
        try:
            logger.info("Initiating transfer to Sales (extension 301)")

            # Get job context which has room and API access
            job_ctx = get_job_context()
            room = job_ctx.room

            # Get the SIP participant (the caller)
            # SIP participants are typically identified by having "sip" in their identity
            sip_participant = None
            for participant in room.remote_participants.values():
                # SIP participants typically have identities like "sip_vodia" or similar
                if "sip" in participant.identity.lower():
                    sip_participant = participant
                    logger.info(f"Found SIP participant: {participant.identity}")
                    break

            if not sip_participant:
                logger.error(f"No SIP participant found in room. Remote participants: {[p.identity for p in room.remote_participants.values()]}")
                raise ToolError("I apologize, but I'm having trouble identifying your call. Please try again.")

            # Use proper SIP URI format per LiveKit documentation
            # Format: sip:extension@pbx_domain
            transfer_to = f"sip:{os.getenv('SIP_SALES_EXTENSION', '301')}@{os.getenv('VODIA_PBX_DOMAIN', 'pbx.techpath.cloud')}"

            logger.info(f"Attempting transfer to Sales with destination: {transfer_to}")

            # Create transfer request
            transfer_request = api.TransferSIPParticipantRequest(
                room_name=room.name,
                participant_identity=sip_participant.identity,
                transfer_to=transfer_to,
                play_dialtone=False
            )

            # Execute transfer - RFC 3515 COMPLIANT VERSION
            # This properly waits for NOTIFY messages to confirm transfer status
            # Requires Vodia PBX to send NOTIFY messages per RFC 3515
            await job_ctx.api.sip.transfer_sip_participant(transfer_request)

            logger.info(f"Successfully transferred to Sales: {transfer_to}")
            # Return empty string - the call is being transferred, no need to speak
            return ""

        except Exception as e:
            logger.error(f"Error in transfer_to_sales: {str(e)}")
            # Include more specific error information for debugging
            error_msg = str(e)
            if "403" in error_msg or "FORBIDDEN" in error_msg:
                logger.error("SIP 403 FORBIDDEN - Check Vodia PBX transfer permissions. SIP REFER may not be enabled on the trunk.")
            elif "timeout" in error_msg.lower() or "deadline_exceeded" in error_msg.lower():
                logger.error("Transfer timeout - Vodia may not be sending NOTIFY messages per RFC 3515. Check Vodia configuration.")
            raise ToolError("I'm sorry, but I'm unable to complete the transfer right now. Please hold while I connect you to someone who can help.")

    @function_tool
    async def transfer_to_support(self, context: RunContext) -> str:
        """Transfer the caller to the Support department.

        Use this when the caller needs help with:
        - Technical issues or problems
        - IT troubleshooting
        - Password resets
        - System errors or outages
        - Software or hardware problems
        - Any technical support

        Returns:
            Success message or error description
        """
        try:
            logger.info("Initiating transfer to Support (extension 351)")

            # Get job context which has room and API access
            job_ctx = get_job_context()
            room = job_ctx.room

            # Get the SIP participant (the caller)
            # SIP participants are typically identified by having "sip" in their identity
            sip_participant = None
            for participant in room.remote_participants.values():
                # SIP participants typically have identities like "sip_vodia" or similar
                if "sip" in participant.identity.lower():
                    sip_participant = participant
                    logger.info(f"Found SIP participant: {participant.identity}")
                    break

            if not sip_participant:
                logger.error(f"No SIP participant found in room. Remote participants: {[p.identity for p in room.remote_participants.values()]}")
                raise ToolError("I apologize, but I'm having trouble identifying your call. Please try again.")

            # Use proper SIP URI format per LiveKit documentation
            # Format: sip:extension@pbx_domain
            transfer_to = f"sip:{os.getenv('SIP_SUPPORT_EXTENSION', '351')}@{os.getenv('VODIA_PBX_DOMAIN', 'pbx.techpath.cloud')}"

            logger.info(f"Attempting transfer to Support with destination: {transfer_to}")

            # Create transfer request
            transfer_request = api.TransferSIPParticipantRequest(
                room_name=room.name,
                participant_identity=sip_participant.identity,
                transfer_to=transfer_to,
                play_dialtone=False
            )

            # Execute transfer - RFC 3515 COMPLIANT VERSION
            # This properly waits for NOTIFY messages to confirm transfer status
            # Requires Vodia PBX to send NOTIFY messages per RFC 3515
            await job_ctx.api.sip.transfer_sip_participant(transfer_request)

            logger.info(f"Successfully transferred to Support: {transfer_to}")
            # Return empty string - the call is being transferred, no need to speak
            return ""

        except Exception as e:
            logger.error(f"Error in transfer_to_support: {str(e)}")
            # Include more specific error information for debugging
            error_msg = str(e)
            if "403" in error_msg or "FORBIDDEN" in error_msg:
                logger.error("SIP 403 FORBIDDEN - Check Vodia PBX transfer permissions. SIP REFER may not be enabled on the trunk.")
            elif "timeout" in error_msg.lower() or "deadline_exceeded" in error_msg.lower():
                logger.error("Transfer timeout - Vodia may not be sending NOTIFY messages per RFC 3515. Check Vodia configuration.")
            raise ToolError("I'm sorry, but I'm unable to complete the transfer right now. Please hold while I connect you to someone who can help.")

    @function_tool
    async def transfer_to_accounts(self, context: RunContext) -> str:
        """Transfer the caller to the Accounts department.

        Use this when the caller wants to:
        - Ask about billing or invoices
        - Make a payment
        - Discuss their account balance
        - Update billing information
        - Ask about charges or fees

        Returns:
            Success message or error description
        """
        try:
            logger.info("Initiating transfer to Accounts (extension 302)")

            # Get job context which has room and API access
            job_ctx = get_job_context()
            room = job_ctx.room

            # Get the SIP participant (the caller)
            # SIP participants are typically identified by having "sip" in their identity
            sip_participant = None
            for participant in room.remote_participants.values():
                # SIP participants typically have identities like "sip_vodia" or similar
                if "sip" in participant.identity.lower():
                    sip_participant = participant
                    logger.info(f"Found SIP participant: {participant.identity}")
                    break

            if not sip_participant:
                logger.error(f"No SIP participant found in room. Remote participants: {[p.identity for p in room.remote_participants.values()]}")
                raise ToolError("I apologize, but I'm having trouble identifying your call. Please try again.")

            # Use proper SIP URI format per LiveKit documentation
            # Format: sip:extension@pbx_domain
            transfer_to = f"sip:{os.getenv('SIP_ACCOUNTS_EXTENSION', '302')}@{os.getenv('VODIA_PBX_DOMAIN', 'pbx.techpath.cloud')}"

            logger.info(f"Attempting transfer to Accounts with destination: {transfer_to}")

            # Create transfer request
            transfer_request = api.TransferSIPParticipantRequest(
                room_name=room.name,
                participant_identity=sip_participant.identity,
                transfer_to=transfer_to,
                play_dialtone=False
            )

            # Execute transfer - RFC 3515 COMPLIANT VERSION
            # This properly waits for NOTIFY messages to confirm transfer status
            # Requires Vodia PBX to send NOTIFY messages per RFC 3515
            await job_ctx.api.sip.transfer_sip_participant(transfer_request)

            logger.info(f"Successfully transferred to Accounts: {transfer_to}")
            # Return empty string - the call is being transferred, no need to speak
            return ""

        except Exception as e:
            logger.error(f"Error in transfer_to_accounts: {str(e)}")
            # Include more specific error information for debugging
            error_msg = str(e)
            if "403" in error_msg or "FORBIDDEN" in error_msg:
                logger.error("SIP 403 FORBIDDEN - Check Vodia PBX transfer permissions. SIP REFER may not be enabled on the trunk.")
            elif "timeout" in error_msg.lower() or "deadline_exceeded" in error_msg.lower():
                logger.error("Transfer timeout - Vodia may not be sending NOTIFY messages per RFC 3515. Check Vodia configuration.")
            raise ToolError("I'm sorry, but I'm unable to complete the transfer right now. Please hold while I connect you to someone who can help.")

    async def on_enter(self):
        """Called when the agent becomes active."""
        logger.info("Agent session started")

        # Generate initial greeting with pre-specified text for faster response
        # Using a specific greeting instead of letting the LLM generate one reduces latency
        await self.session.say(
            "Thank you for calling TechPath. I'm Alix, an AI assistant. How can I help you today?",
            allow_interruptions=True
        )

    async def on_exit(self):
        """Called when the agent session ends."""
        logger.info("Agent session ended")


async def entrypoint(ctx: agents.JobContext):
    """Main entry point for the agent worker."""

    logger.info(f"Agent started in room: {ctx.room.name}")

    # Configure the voice pipeline
    session = AgentSession(
        # Speech-to-Text
        stt=deepgram.STT(
            model="nova-2",
            language="en",
        ),

        # Large Language Model
        llm=openai.LLM(
            model=os.getenv("LLM_CHOICE", "gpt-4o"),
            temperature=0.7,
        ),

        # Text-to-Speech
        tts=openai.TTS(
            model=os.getenv("LIVEKIT_TTS_MODEL", "tts-1"),
            voice=os.getenv("LIVEKIT_TTS_VOICE", "alloy"),
            speed=1.0,
        ),

        # Voice Activity Detection
        vad=silero.VAD.load(),

        # Note: MultilingualModel() turn detection disabled due to Windows/Python 3.13 IPC compatibility issue
        # Using default VAD-based turn detection instead, which works great for telephony

        # MCP servers
        mcp_servers=[mcp.MCPServerHTTP(url="http://localhost:8089/mcp",)],
    )

    # Start the session
    await session.start(
        room=ctx.room,
        agent=Assistant(),
        # room_input_options=RoomInputOptions(
            # Enable noise cancellation
            # noise_cancellation=noise_cancellation.BVC(),
            # For telephony, use: noise_cancellation.BVCTelephony()
        # ),
        room_output_options=RoomOutputOptions(transcription_enabled=True),
    )

    # Handle session events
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
            # keep default WorkerType.ROOM unless you truly want per-publisher processes
            worker_type=WorkerType.ROOM,
            # IMPORTANT: give your worker a name for dispatch matching
            agent_name=os.getenv("AGENT_NAME", "*"),
        )
    )
