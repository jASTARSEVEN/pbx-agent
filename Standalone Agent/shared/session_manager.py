"""
Warm Transfer Session Manager

This module manages the state and coordination of warm transfer operations,
including consultation rooms, technician calls, and call merging.
"""

import os
import logging
import asyncio
from enum import Enum
from typing import Optional, Dict, Any
from dataclasses import dataclass
from livekit import rtc, api
from livekit.agents import JobContext, BackgroundAudioPlayer, AudioConfig, BuiltinAudioClip, AgentSession, Agent, RunContext, function_tool
from livekit.plugins import openai
from openai.types.beta.realtime.session import TurnDetection

logger = logging.getLogger(__name__)


class TransferState(Enum):
    """States of a warm transfer operation"""
    IDLE = "idle"
    VALIDATING_TICKET = "validating_ticket"
    LOOKING_UP_EXTENSION = "looking_up_extension"
    PLACING_ON_HOLD = "placing_on_hold"
    CALLING_TECHNICIAN = "calling_technician"
    CONSULTING = "consulting"
    MERGING = "merging"
    MERGED = "merged"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass
class TransferContext:
    """Context information for a transfer"""
    ticket_number: str
    technician_name: str
    technician_extension: str
    caller_name: Optional[str] = None
    caller_phone: Optional[str] = None
    ticket_summary: Optional[str] = None


class ConsultationAgent(Agent):
    """
    Agent that briefs technicians in consultation room during warm transfer.

    This agent:
    - Joins the consultation room when technician answers
    - Briefs technician about the caller and ticket
    - Listens for yes/no response
    - Sets shared state via tool call
    """

    def __init__(self, transfer_context: TransferContext):
        """
        Initialize consultation agent.

        Args:
            transfer_context: Context about the transfer (ticket, caller, etc.)
        """
        self.transfer_context = transfer_context
        self.technician_accepted = None  # Will be True/False after response
        self.response_received = False

        # Build instructions with context
        caller_info = f"{transfer_context.caller_name}" if transfer_context.caller_name else "a caller"
        phone_info = f" at {transfer_context.caller_phone}" if transfer_context.caller_phone else ""
        summary_info = f"\n\nTicket Summary: {transfer_context.ticket_summary}" if transfer_context.ticket_summary else ""

        super().__init__(
            instructions=f"""You are briefing a technician about an incoming call transfer.

CONTEXT:
- Caller: {caller_info}{phone_info}
- Ticket: #{transfer_context.ticket_number}{summary_info}

YOUR TASK:
1. Greet the technician briefly: "Hi, I have {caller_info} on hold regarding ticket {transfer_context.ticket_number}."
2. Ask: "Can you take this call?"
3. Listen for their response (yes/no)
4. Call the record_response tool with their answer (true for yes, false for no)
5. The tool will return a confirmation message - SPEAK IT OUT LOUD to the technician
6. End the conversation naturally

WORKFLOW EXAMPLE:
- Technician says "yes" → Call record_response(accepted=true) → Tool returns "Thank you, connecting you now." → SAY: "Thank you, connecting you now."
- Technician says "no" → Call record_response(accepted=false) → Tool returns "Thank you, I'll let them know you're unavailable." → SAY: "Thank you, I'll let them know you're unavailable."

CRITICAL: You MUST speak the confirmation message returned by the tool before ending the conversation.

KEEP IT BRIEF and ALWAYS call record_response tool after getting an answer.
"""
        )

    async def on_enter(self):
        """Called when agent joins consultation room"""
        logger.info("ConsultationAgent entered - briefing technician")

        # Generate initial briefing with specific format
        caller_name = self.transfer_context.caller_name or "a caller"
        ticket = self.transfer_context.ticket_number

        await self.session.generate_reply(
            instructions=f"Say exactly: 'Hi, I have {caller_name} calling regarding ticket {ticket}. Would you like to talk to them?'"
        )

    @function_tool
    async def record_response(self, context: RunContext, accepted: bool) -> str:
        """Record the technician's response to the transfer request.

        Args:
            accepted: True if technician said yes, False if they said no

        Returns:
            Confirmation message
        """
        logger.info(f"Technician response recorded: {'ACCEPTED' if accepted else 'DECLINED'}")
        self.technician_accepted = accepted
        self.response_received = True

        if accepted:
            return "Thank you, connecting you now."
        else:
            return "Thank you, I'll let them know you're unavailable."


class WarmTransferSessionManager:
    """
    Manages the lifecycle of a warm transfer operation.

    Coordinates:
    - Placing customer on hold
    - Creating consultation room
    - Calling technician
    - Briefing technician
    - Merging calls or returning to customer
    """

    def __init__(self, job_ctx: JobContext, customer_room: rtc.Room, agent_session):
        """
        Initialize session manager.

        Args:
            job_ctx: LiveKit job context for API access
            customer_room: Room containing the customer call
            agent_session: The AgentSession for hold music management
        """
        self.job_ctx = job_ctx
        self.customer_room = customer_room
        self.agent_session = agent_session
        self.state = TransferState.IDLE

        # Transfer tracking
        self.transfer_context: Optional[TransferContext] = None
        self.consultation_room: Optional[rtc.Room] = None
        self.consultation_room_name: Optional[str] = None
        self.technician_participant: Optional[rtc.Participant] = None
        self.hold_music_player: Optional[BackgroundAudioPlayer] = None

        # Get outbound trunk ID from environment
        self.outbound_trunk_id = os.getenv('LIVEKIT_OUTBOUND_TRUNK_ID')
        if not self.outbound_trunk_id or self.outbound_trunk_id == 'your-outbound-trunk-id-here':
            logger.warning(
                "LIVEKIT_OUTBOUND_TRUNK_ID not configured. "
                "Warm transfers will fail until outbound trunk is set up."
            )

    async def start_warm_transfer(
        self,
        transfer_context: TransferContext,
        timeout_seconds: int = 30
    ) -> Dict[str, Any]:
        """
        Execute a warm transfer operation with technician briefing.

        Workflow:
        1. Place customer on hold
        2. Call technician in separate consultation room
        3. ConsultationAgent briefs technician and gets yes/no
        4. End consultation call
        5. Return to customer
        6. If YES: Cold transfer customer to technician
        7. If NO: Inform customer and offer alternatives

        Args:
            transfer_context: Transfer context with ticket and technician info
            timeout_seconds: How long to wait for technician to answer

        Returns:
            Dict with transfer result:
                - success (bool): Whether transfer succeeded
                - state (str): Final state
                - message (str): Description of result
                - accepted (bool): Whether technician accepted the transfer
                - extension (str): Technician's extension (for cold transfer)
        """
        self.transfer_context = transfer_context

        try:
            # Step 1: Place customer on hold
            self.state = TransferState.PLACING_ON_HOLD
            await self.place_customer_on_hold()

            # Step 2: Create consultation room and call technician
            self.state = TransferState.CALLING_TECHNICIAN
            await self.create_consultation_room()

            # Step 3: Call technician
            tech_answered = await self.call_technician(timeout_seconds)

            if not tech_answered:
                # Technician didn't answer - return to customer
                self.state = TransferState.FAILED
                await self.return_to_customer()
                return {
                    "success": False,
                    "state": "no_answer",
                    "message": "not_available",  # Generic message - handled by agent
                    "accepted": False
                }

            # Step 4: Deploy ConsultationAgent to brief technician
            self.state = TransferState.CONSULTING
            logger.info("Deploying ConsultationAgent to brief technician")

            accepted = await self.brief_technician(timeout_seconds=30)

            # Step 5: Cleanup consultation room
            await self.cleanup_consultation_room()

            # Step 6: Wait for PBX to fully disconnect technician
            # This prevents "BUSY_HERE" error when attempting cold transfer
            logger.info("Waiting for technician line to clear before transfer...")
            await asyncio.sleep(2.0)

            # Step 7: Return to customer
            await self.return_to_customer()

            if accepted:
                # Technician accepted - return success
                # Main agent will perform cold transfer
                self.state = TransferState.MERGED
                return {
                    "success": True,
                    "state": "accepted",
                    "message": f"Technician accepted the call",
                    "accepted": True,
                    "extension": transfer_context.technician_extension
                }
            else:
                # Technician declined
                self.state = TransferState.FAILED
                return {
                    "success": False,
                    "state": "declined",
                    "message": "not_available",  # Generic message - handled by agent
                    "accepted": False
                }

        except Exception as e:
            logger.error(f"Warm transfer failed: {e}", exc_info=True)
            self.state = TransferState.FAILED
            await self.cleanup_consultation_room()
            await self.return_to_customer()
            return {
                "success": False,
                "state": "error",
                "message": "not_available",  # Generic message - handled by agent
                "accepted": False
            }

    async def place_customer_on_hold(self):
        """Place customer on hold with hold music."""
        logger.info("Placing customer on hold")

        try:
            # Disable agent audio input/output to caller
            # This prevents the agent from listening to or speaking to the caller
            self.agent_session.input.set_audio_enabled(False)
            self.agent_session.output.set_audio_enabled(False)

            # Check for custom hold music file
            import pathlib
            hold_music_path = pathlib.Path(__file__).parent / "assets" / "moh.wav"

            if hold_music_path.exists():
                # Use custom hold music file
                # ambient_sound automatically loops continuously
                logger.info(f"Using custom hold music: {hold_music_path}")
                self.hold_music_player = BackgroundAudioPlayer(
                    ambient_sound=str(hold_music_path)
                )
            else:
                # Fallback to built-in office ambience
                logger.warning("No custom hold music found at assets/moh.wav, using built-in office ambience")
                self.hold_music_player = BackgroundAudioPlayer(
                    ambient_sound=AudioConfig(
                        BuiltinAudioClip.OFFICE_AMBIENCE,
                        volume=0.5
                    )
                )

            # Start the player - this publishes the audio track to the room
            await self.hold_music_player.start(
                room=self.customer_room,
                agent_session=self.agent_session
            )

            logger.info("Customer placed on hold with music")

        except Exception as e:
            logger.error(f"Failed to place customer on hold: {e}")
            raise

    async def create_consultation_room(self):
        """Create a consultation room for briefing the technician."""
        try:
            # Generate unique consultation room name
            import uuid
            room_suffix = str(uuid.uuid4())[:8]
            self.consultation_room_name = f"consultation-{room_suffix}"

            logger.info(f"Creating consultation room: {self.consultation_room_name}")

            # Create the room (it will be auto-created when participant joins)
            # For LiveKit, rooms are created implicitly when first participant joins

            logger.info(f"Consultation room ready: {self.consultation_room_name}")

        except Exception as e:
            logger.error(f"Failed to create consultation room: {e}")
            raise

    async def call_technician(self, timeout_seconds: int = 30) -> bool:
        """
        Call the technician's extension.

        Args:
            timeout_seconds: How long to wait for answer

        Returns:
            bool: True if technician answered, False otherwise
        """
        if not self.outbound_trunk_id:
            raise Exception("Outbound SIP trunk not configured")

        if not self.transfer_context:
            raise Exception("Transfer context not set")

        extension = self.transfer_context.technician_extension
        logger.info(f"Calling technician at extension {extension}")

        try:
            # Create SIP participant (outbound call to technician)
            # Set caller ID to "Ai Bot" using sip_number parameter
            request = api.CreateSIPParticipantRequest(
                sip_trunk_id=self.outbound_trunk_id,
                sip_call_to=extension,  # Extension to call
                sip_number="Ai Bot",  # Caller ID display name
                room_name=self.consultation_room_name,
                participant_identity=f"tech-{extension}",
                participant_name=f"Technician {extension}",
                dtmf="",
                play_ringtone=True,
                hide_phone_number=False
            )

            # Make the call with timeout
            try:
                result = await asyncio.wait_for(
                    self.job_ctx.api.sip.create_sip_participant(request),
                    timeout=timeout_seconds
                )

                logger.info(f"Technician answered: {result}")
                # Store participant info
                self.technician_participant = result
                return True

            except asyncio.TimeoutError:
                logger.warning(f"Technician did not answer within {timeout_seconds} seconds")
                return False

        except Exception as e:
            logger.error(f"Failed to call technician: {e}", exc_info=True)
            return False

    async def brief_technician(self, timeout_seconds: int = 30) -> bool:
        """
        Deploy ConsultationAgent to brief technician and get acceptance.

        Creates a new AgentSession in the consultation room, deploys ConsultationAgent,
        waits for technician to respond yes/no, then determines acceptance.

        Args:
            timeout_seconds: How long to wait for technician response

        Returns:
            bool: True if technician accepted, False otherwise
        """
        try:
            logger.info("Starting technician briefing in consultation room")

            # Create a new room connection for the consultation agent
            consult_room = rtc.Room()

            # Generate token for consultation agent
            token = (
                api.AccessToken()
                .with_identity("consultation-agent")
                .with_grants(
                    api.VideoGrants(
                        room_join=True,
                        room=self.consultation_room_name,
                        can_publish=True,
                        can_subscribe=True,
                        can_update_own_metadata=True,
                    )
                )
                .to_jwt()
            )

            # Connect to consultation room
            await consult_room.connect(os.getenv("LIVEKIT_URL"), token)
            logger.info(f"Consultation agent connected to room: {self.consultation_room_name}")

            # Create consultation agent
            consultation_agent = ConsultationAgent(self.transfer_context)

            # Create agent session for consultation - use same configuration as main agent
            # Use OpenAI Realtime API with faster turn detection for quicker responses
            consult_session = AgentSession(
                llm=openai.realtime.RealtimeModel(
                    voice="alloy",  # Use alloy voice for consultation
                    temperature=0.8,
                    turn_detection=TurnDetection(
                        type="server_vad",
                        threshold=0.5,
                        prefix_padding_ms=300,
                        silence_duration_ms=500  # Faster than default for quick yes/no responses
                    )
                )
            )

            # Start the consultation session
            await consult_session.start(room=consult_room, agent=consultation_agent)

            # Wait for consultation to complete or timeout
            # Monitor the agent's internal state to detect yes/no response
            start_time = asyncio.get_event_loop().time()
            while (asyncio.get_event_loop().time() - start_time) < timeout_seconds:
                # Check if technician has responded
                # The ConsultationAgent will update its own state
                if consultation_agent.response_received:
                    accepted = consultation_agent.technician_accepted
                    logger.info(f"Technician response detected: {'ACCEPTED' if accepted else 'DECLINED'}")

                    # Wait for agent to finish speaking confirmation message
                    # The record_response tool returns a message that the agent should speak
                    logger.info("Waiting for ConsultationAgent to finish speaking confirmation...")
                    await asyncio.sleep(3.0)  # Give time for confirmation message to be spoken

                    # Disconnect consultation session
                    await consult_room.disconnect()
                    return accepted

                await asyncio.sleep(0.5)

            # Timeout - assume declined
            logger.warning("Technician briefing timed out - assuming declined")
            await consult_room.disconnect()
            return False

        except Exception as e:
            logger.error(f"Error during technician briefing: {e}", exc_info=True)
            return False


    async def cleanup_consultation_room(self):
        """Clean up the consultation room and disconnect technician."""
        logger.info("Cleaning up consultation room")

        try:
            # Disconnect all participants from consultation room
            if self.consultation_room_name and self.technician_participant:
                try:
                    await self.job_ctx.api.room.remove_participant(
                        api.RoomParticipantIdentity(
                            room=self.consultation_room_name,
                            identity=self.technician_participant.participant_identity
                        )
                    )
                    logger.info("Technician removed from consultation room")
                except Exception as e:
                    logger.warning(f"Failed to remove technician from consultation room: {e}")

            # Reset consultation tracking
            self.consultation_room_name = None
            self.technician_participant = None

        except Exception as e:
            logger.error(f"Error cleaning up consultation room: {e}")


    async def return_to_customer(self):
        """
        Return to customer after failed transfer.

        Stops hold music and cleans up consultation room.
        """
        logger.info("Returning to customer after failed transfer")

        try:
            # Stop hold music first
            if self.hold_music_player:
                await self.hold_music_player.aclose()
                self.hold_music_player = None

            # Re-enable agent audio to caller
            self.agent_session.input.set_audio_enabled(True)
            self.agent_session.output.set_audio_enabled(True)

            # Wait for audio tracks to fully reconnect before agent speaks
            # This prevents the first part of the agent's message from being cut off
            await asyncio.sleep(0.5)

            # Clean up consultation room if it was created
            await self.cleanup()

            logger.info("Returned to customer successfully")

        except Exception as e:
            logger.error(f"Error returning to customer: {e}")

    async def cleanup(self):
        """Clean up resources after transfer (success or failure)."""
        logger.info("Cleaning up transfer resources")

        try:
            # Disconnect technician if still in consultation room
            if self.consultation_room_name and self.technician_participant:
                try:
                    await self.job_ctx.api.room.remove_participant(
                        api.RoomParticipantIdentity(
                            room=self.consultation_room_name,
                            identity=self.technician_participant.participant_identity
                        )
                    )
                except Exception as e:
                    logger.warning(f"Failed to remove technician participant: {e}")

            # Stop hold music if still playing
            if self.hold_music_player:
                await self.hold_music_player.aclose()
                self.hold_music_player = None

            # Reset state
            self.consultation_room = None
            self.consultation_room_name = None
            self.technician_participant = None
            self.state = TransferState.IDLE

            logger.info("Cleanup completed")

        except Exception as e:
            logger.error(f"Error during cleanup: {e}")
