# Assets Directory

This directory contains audio files and other assets used by the TechPath PBX voice agent.

## Hold Music Setup (REQUIRED)

The warm transfer system uses custom hold music for better caller experience.

**TO ADD HOLD MUSIC:**
1. Download or create a hold music file (MP3 recommended)
2. Name it exactly: `hold_music.mp3`
3. Place it in this directory: `pbx-agent/assets/hold_music.mp3`

**If no custom file is found:**
- Falls back to built-in `OFFICE_AMBIENCE` (very short, not ideal)
- Check logs for: "No custom hold music found, using built-in office ambience"

**Supported Formats:**
- **MP3** (recommended - best compatibility)
- WAV, AAC, FLAC, OGG, Opus, WebM, MP4
- Any sample rate (automatically handled by LiveKit)
- Mono or stereo

**Music will automatically loop** during hold time.

**Free Royalty-Free Music Sources:**
- **Incompetech** (Kevin MacLeod): https://incompetech.com/music/royalty-free/
  - Good for: Professional, calm background music
  - Search for "Corporate" or "Ambient"
- **YouTube Audio Library**: https://www.youtube.com/audiolibrary
  - Filter by "No attribution required"
- **Free Music Archive**: https://freemusicarchive.org/
  - Filter by CC0 (Public Domain)

**Recommended Style:**
- Calm, neutral instrumental music
- 1-3 minutes long (will loop automatically)
- No lyrics (professional appearance)
- Not too loud or intense

## Current Files
- `README.md` - This file
- `hold_music.mp3` - (ADD THIS FILE) Custom hold music
