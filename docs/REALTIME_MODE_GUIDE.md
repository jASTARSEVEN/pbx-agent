# Realtime API Mode Selection Guide

## Quick Start

Your agent now supports **two Realtime API modes** that you can switch between using the `.env` file.

---

## Mode Options

### 🚀 Full Mode (Default)

**Configuration:**
```bash
REALTIME_MODE=full
```

**What it does:**
- OpenAI Realtime API handles **everything** (speech understanding + TTS)
- Single end-to-end model

**Pros:**
- ✅ **Fastest possible** (~200-500ms latency)
- ✅ Most natural conversation flow
- ✅ Lowest cost (no separate TTS calls)
- ✅ Best interruption handling

**Cons:**
- ❌ May have choppy/clipped audio on telephony
- ❌ Audio quality varies by network/codec

**Best for:**
- WebRTC calls (browser/app)
- When speed is critical
- Testing/development

---

### 🎵 Hybrid Mode (Best Audio)

**Configuration:**
```bash
REALTIME_MODE=hybrid
```

**What it does:**
- OpenAI Realtime API for **speech understanding**
- Separate OpenAI TTS for **audio output**

**Pros:**
- ✅ **Crystal clear audio** (same as traditional pipeline)
- ✅ No choppy/clipped audio
- ✅ Better telephony compatibility
- ✅ Still fast conversation understanding

**Cons:**
- ❌ Slightly slower (~500-800ms latency)
- ❌ Higher cost (separate TTS API calls)
- ❌ Additional API latency for speech generation

**Best for:**
- **SIP telephony** (your current use case)
- When audio quality is critical
- Production environments

---

## How to Switch Modes

### Option 1: Edit `.env` File

Open `pbx-agent/.env` and change:

```bash
# For fastest speed (may have choppy audio)
REALTIME_MODE=full

# OR

# For best audio quality (recommended for telephony)
REALTIME_MODE=hybrid
```

### Option 2: Command Line Override

```bash
# Test with full mode
REALTIME_MODE=full uv run python livekit_mcp_agent.py dev

# Test with hybrid mode
REALTIME_MODE=hybrid uv run python livekit_mcp_agent.py dev
```

### After Changing

**Restart the agent** for changes to take effect:
```bash
# Stop current agent (Ctrl+C)
# Start with new mode
uv run python livekit_mcp_agent.py dev
```

---

## Performance Comparison

| Metric | Full Mode | Hybrid Mode |
|--------|-----------|-------------|
| **Greeting Latency** | 200-500ms | 500-800ms |
| **Response Latency** | 200-400ms | 400-700ms |
| **Audio Quality** | ⚠️ Variable | ✅ Excellent |
| **Telephony Compatibility** | ⚠️ May clip | ✅ Perfect |
| **Cost per minute** | ~$0.30 | ~$0.35 |
| **Interruption Handling** | ✅ Excellent | ✅ Excellent |

---

## Recommendations

### For Your PBX Use Case (TechPath)

**Recommended: `hybrid` mode**

Reasons:
- SIP telephony benefits from consistent audio quality
- Professional reception experience requires clear audio
- Latency difference (200-300ms) is acceptable for routing calls
- No caller complaints about choppy audio

### When to Use Full Mode

- Testing new features (faster iteration)
- WebRTC-based calls (better codec support)
- Speed is more important than audio perfection
- After upgrading to G.722 codec on Vodia (may improve audio)

---

## Testing Both Modes

### Quick Test Procedure

1. **Test Full Mode:**
   ```bash
   # Set in .env
   REALTIME_MODE=full

   # Restart agent
   uv run python livekit_mcp_agent.py dev

   # Make test call
   # Note: Speed, audio quality
   ```

2. **Test Hybrid Mode:**
   ```bash
   # Set in .env
   REALTIME_MODE=hybrid

   # Restart agent
   uv run python livekit_mcp_agent.py dev

   # Make test call
   # Note: Speed, audio quality
   ```

3. **Compare Results:**
   - Which has better audio quality?
   - Is the latency difference noticeable?
   - Which provides better user experience?

---

## Technical Details

### Full Mode Architecture

```
Caller → LiveKit SIP → Realtime API → LiveKit SIP → Caller
                         ↓
                    (Speech + TTS)
```

**Single model handles:**
- Speech-to-text
- Language understanding
- Response generation
- Text-to-speech

### Hybrid Mode Architecture

```
Caller → LiveKit SIP → Realtime API → OpenAI TTS → LiveKit SIP → Caller
                         ↓                ↓
                   (Speech → Text)   (Text → Speech)
```

**Two-step process:**
1. Realtime API: Speech → Text understanding
2. OpenAI TTS: Text → Speech output

---

## Cost Comparison

### Full Mode
- **Realtime API only**: ~$0.30/min
- **Total**: ~$0.30/min

### Hybrid Mode
- **Realtime API (text only)**: ~$0.06/min (input only)
- **OpenAI TTS**: ~$0.015/1K characters (~$0.05/min typical)
- **Total**: ~$0.11/min

**Note:** Hybrid mode is actually **cheaper** because Realtime API in text-only mode doesn't charge for audio output!

---

## Troubleshooting

### Full Mode Issues

**Symptom:** Choppy/clipped audio

**Solutions:**
1. Try different voice in `.env`: `LIVEKIT_TTS_VOICE=echo`
2. Check Vodia codec settings (enable G.722)
3. Switch to hybrid mode

**Symptom:** Audio cutting out

**Solutions:**
1. Check network quality
2. Verify firewall allows UDP 50000-60000
3. Try hybrid mode

### Hybrid Mode Issues

**Symptom:** Too much latency

**Solutions:**
1. Switch to full mode
2. Optimize network connection
3. Use faster TTS model (already using `tts-1`, the fastest)

**Symptom:** Still choppy audio

**Solutions:**
1. Check Vodia codec settings (should use G.722)
2. Verify network quality
3. Check logs for TTS errors

---

## Monitoring Mode in Logs

When the agent starts, check the logs:

```
INFO:__mp_main__:Agent started in room: call-_vodia_xxxxx
INFO:__mp_main__:Realtime API mode: full
INFO:__mp_main__:Using Realtime API with built-in TTS (full mode)
```

Or:

```
INFO:__mp_main__:Agent started in room: call-_vodia_xxxxx
INFO:__mp_main__:Realtime API mode: hybrid
INFO:__mp_main__:Using Realtime API with separate TTS (hybrid mode)
```

This confirms which mode is active.

---

## Current Recommendation

**Start with:** `REALTIME_MODE=hybrid`

**Reason:** Based on your testing, full mode had choppy audio but hybrid mode had perfect audio quality. The slight latency increase is worth the reliability.

**Future:** After Vodia codec optimization (G.722), you can re-test full mode to see if audio quality improves.

---

**Last Updated:** 2025-11-06
**Current Default:** `REALTIME_MODE=full` (can change in `.env`)
**Recommended for Production:** `REALTIME_MODE=hybrid`
