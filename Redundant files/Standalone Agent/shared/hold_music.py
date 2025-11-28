"""
Hold Music Module

This module provides utilities for playing hold music to callers during
warm transfer operations.
"""

import os
import logging
import asyncio
from pathlib import Path
from typing import Optional
from livekit import rtc

logger = logging.getLogger(__name__)


class HoldMusicPlayer:
    """
    Manages hold music playback for a room.
    """

    def __init__(self, room: rtc.Room, audio_file_path: Optional[str] = None):
        """
        Initialize hold music player.

        Args:
            room: LiveKit room to play hold music in
            audio_file_path: Path to hold music WAV file. If None, uses default.
        """
        self.room = room
        self.audio_track: Optional[rtc.LocalAudioTrack] = None
        self.is_playing = False

        # Default to hold_music.wav in assets directory
        if audio_file_path is None:
            assets_dir = Path(__file__).parent / "assets"
            audio_file_path = str(assets_dir / "hold_music.wav")

        self.audio_file_path = audio_file_path

        # Check if file exists
        if not os.path.exists(self.audio_file_path):
            logger.warning(
                f"Hold music file not found: {self.audio_file_path}. "
                "Hold will be silent. See assets/README.md for setup instructions."
            )
            self.audio_file_path = None

    async def start(self) -> bool:
        """
        Start playing hold music.

        Returns:
            bool: True if playback started successfully, False otherwise
        """
        if self.is_playing:
            logger.warning("Hold music is already playing")
            return True

        if not self.audio_file_path:
            logger.info("No hold music file configured - using silent hold")
            self.is_playing = True
            return False

        try:
            logger.info(f"Starting hold music from: {self.audio_file_path}")

            # Create audio source from file
            audio_source = rtc.AudioSource(sample_rate=48000, num_channels=1)

            # Create track from source
            self.audio_track = rtc.LocalAudioTrack.create_audio_track(
                "hold_music",
                audio_source
            )

            # Publish the track to the room
            await self.room.local_participant.publish_track(
                self.audio_track,
                rtc.TrackPublishOptions(source=rtc.TrackSource.SOURCE_MICROPHONE)
            )

            # Start publishing audio data from the file
            # Note: This is a simplified version. In production, you'd want to:
            # 1. Read the WAV file
            # 2. Convert to appropriate format
            # 3. Push frames to audio_source
            # 4. Loop the audio
            #
            # For now, we'll use a simple approach with asyncio.create_task
            # to read and publish the audio file in a background task
            asyncio.create_task(self._play_audio_loop(audio_source))

            self.is_playing = True
            logger.info("Hold music playback started")
            return True

        except Exception as e:
            logger.error(f"Failed to start hold music: {e}")
            return False

    async def stop(self):
        """Stop playing hold music."""
        if not self.is_playing:
            logger.debug("Hold music is not playing, nothing to stop")
            return

        try:
            if self.audio_track:
                # Unpublish the track
                await self.room.local_participant.unpublish_track(self.audio_track.sid)
                self.audio_track = None

            self.is_playing = False
            logger.info("Hold music playback stopped")

        except Exception as e:
            logger.error(f"Error stopping hold music: {e}")
            self.is_playing = False

    async def _play_audio_loop(self, audio_source: rtc.AudioSource):
        """
        Background task to read audio file and push frames to the source.

        This is a placeholder implementation. For production use, you would:
        1. Use a library like soundfile or scipy to read WAV data
        2. Convert to the correct format (48kHz, mono, 16-bit PCM)
        3. Push frames to audio_source in a loop
        4. Handle looping when the file ends

        Args:
            audio_source: Audio source to push frames to
        """
        try:
            # TODO: Implement actual audio file reading and playback
            # For now, this is a placeholder that would need to be implemented
            # using a library like soundfile or scipy.io.wavfile

            logger.warning(
                "Hold music playback implementation is a placeholder. "
                "Actual audio playback needs to be implemented using soundfile or similar library."
            )

            # Keep the coroutine alive while playing
            while self.is_playing:
                await asyncio.sleep(1)

        except Exception as e:
            logger.error(f"Error in audio playback loop: {e}")
            self.is_playing = False


# Convenience functions for simple use cases

async def start_hold_music(room: rtc.Room, audio_file_path: Optional[str] = None) -> Optional[HoldMusicPlayer]:
    """
    Start playing hold music in a room.

    Args:
        room: LiveKit room to play hold music in
        audio_file_path: Optional path to hold music file

    Returns:
        HoldMusicPlayer: Player instance, or None if failed to start
    """
    player = HoldMusicPlayer(room, audio_file_path)
    success = await player.start()
    return player if success else None


async def stop_hold_music(player: Optional[HoldMusicPlayer]):
    """
    Stop hold music playback.

    Args:
        player: HoldMusicPlayer instance to stop
    """
    if player:
        await player.stop()
