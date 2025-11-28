# Audio Quality Optimization Guide

## Current Settings

### ✅ Just Enabled: Krisp Noise Cancellation for Telephony

**What it does:**
- Removes background noise from caller's audio
- Optimized for SIP telephony environments
- Improves clarity for the Realtime API

**Configuration** (lines 429-433 in `livekit_mcp_agent.py`):
```python
room_input_options=RoomInputOptions(
    noise_cancellation=noise_cancellation.BVCTelephony(),
)
```

---

## Audio Quality Factors

### 1. OpenAI Realtime API Audio Format

**Fixed by OpenAI** (cannot be changed in agent code):
- **Format**: PCM16 (16-bit linear PCM)
- **Sample Rate**: 24kHz
- **Channels**: Mono

This is high-quality audio and should not cause clipping/choppiness.

---

### 2. SIP Trunk Codec Settings

**Most likely cause of choppy audio** - Vodia PBX codec configuration.

#### Narrowband vs Wideband

**Narrowband (8kHz)** - Traditional phone quality:
- Codecs: G.711 (PCMU/PCMA), G.729
- Sample rate: 8kHz
- Sounds: Muffled, telephone-like
- **May cause clipping when converting from 24kHz → 8kHz**

**Wideband (16kHz)** - HD Voice quality:
- Codecs: G.722, Opus
- Sample rate: 16kHz
- Sounds: Clearer, more natural
- **Better match for OpenAI's 24kHz output**

#### Check Your Vodia Trunk Settings

1. Log into Vodia PBX web interface
2. Navigate to your SIP trunk configuration
3. Look for "Codec Settings" or "Audio Codecs"
4. **Recommended order**:
   - G.722 (wideband, 16kHz) - **BEST for LiveKit**
   - PCMU/PCMA (narrowband, 8kHz) - fallback
   - Avoid G.729 if possible (licensed, compressed)

#### Example Vodia Codec Configuration

```
Preferred Codecs (in order):
1. G.722
2. PCMU (G.711 μ-law)
3. PCMA (G.711 A-law)
```

---

### 3. Network Quality

**Symptoms of network issues:**
- Audio cuts in and out
- Robotic/choppy sound
- Delayed responses
- Echo or feedback

**Check:**
- Packet loss between Vodia PBX and LiveKit server
- Jitter (variation in packet arrival times)
- Bandwidth availability
- Firewall/NAT configuration

**LiveKit SIP requires:**
- **UDP ports**: 50000-60000 (for RTP audio)
- **TCP/UDP port**: 5060 (for SIP signaling)
- Low latency connection to LiveKit server

---

### 4. LiveKit Server Location

Your LiveKit server: `wss://livekit.ctrlaltdel.cc`

**Important:**
- If this is self-hosted, ensure it has good network connectivity to:
  - Vodia PBX (for SIP audio)
  - OpenAI servers (for Realtime API)
  - Your test phone location

**Latency impact:**
- LiveKit ↔ Vodia: High packet loss = choppy audio
- LiveKit ↔ OpenAI: High latency = slow responses (but shouldn't cause clipping)

---

## Troubleshooting Steps

### Step 1: Verify Codec in Logs

When you make a call, check the SIP logs to see which codec was negotiated.

Look in `logs/sip.log` for lines like:
```
Codec negotiated: G.722
```

or

```
Codec negotiated: PCMU
```

If using PCMU/PCMA (8kHz), this is likely causing the choppy audio.

---

### Step 2: Enable G.722 on Vodia Trunk

**Vodia PBX Configuration:**

1. Go to **Trunks** → Your LiveKit trunk
2. Navigate to **Settings** → **Codecs**
3. Enable and prioritize:
   - ✅ **G.722** (16kHz wideband)
   - ✅ PCMU/PCMA (8kHz fallback)
4. Save and restart trunk

**Test Call:**
Make a new call and verify the codec in logs.

---

### Step 3: Test Network Quality

Run a network test between your PBX and LiveKit:

```bash
# From Vodia PBX server (if you have access)
ping livekit.ctrlaltdel.cc

# Check for:
# - Low latency (< 50ms ideal)
# - No packet loss (0% loss ideal)
# - Consistent timing (low jitter)
```

---

### Step 4: Verify Krisp Noise Cancellation

After restarting the agent with the new noise cancellation setting:

1. Check logs for Krisp initialization:
   ```
   INFO:livekit.agents:noise cancellation enabled
   ```

2. Make a test call with background noise
3. Verify agent understands you clearly despite noise

---

## Expected Audio Quality After Fixes

### With G.722 Codec
- ✅ Clear, natural voice
- ✅ No clipping or distortion
- ✅ Minimal compression artifacts
- ✅ Good match for OpenAI Realtime API

### With PCMU/PCMA Codec
- ⚠️ "Telephone quality" sound
- ⚠️ May have some compression artifacts
- ⚠️ Possible clipping during high-frequency sounds
- ⚠️ Still functional but not ideal

---

## OpenAI Realtime API Audio Settings

**Currently used** (from your configuration):

```python
llm=openai.realtime.RealtimeModel(
    voice="alloy",        # Voice selection
    temperature=0.8,      # Response variety
    # Audio format is fixed by OpenAI:
    # - 24kHz sample rate
    # - PCM16 format
    # - Mono channel
)
```

**Cannot be changed:**
- Audio format (PCM16)
- Sample rate (24kHz)
- Channel count (mono)

**Can be changed:**
- `voice`: alloy, echo, shimmer, coral, sage, verse
  - Try different voices to see if some sound better over telephony
  - **Recommendation**: "echo" is often clearest for telephony

---

## Recommended Configuration Changes

### 1. In Agent Code (Already Done)

✅ **Enabled Krisp noise cancellation** for telephony

### 2. In Vodia PBX (You Need to Do)

**Priority 1**: Enable G.722 codec
- Settings → Trunks → [Your LiveKit Trunk] → Codecs
- Set codec order: G.722, PCMU, PCMA

**Priority 2**: Verify trunk network settings
- Ensure no NAT issues
- Verify firewall allows UDP 50000-60000

### 3. Optional: Try Different Voice

If clipping persists after codec change, try a different voice:

In `.env` file:
```bash
# Try "echo" voice (often clearest for telephony)
LIVEKIT_TTS_VOICE=echo
```

Restart agent to apply.

---

## Testing Procedure

After making codec changes on Vodia:

1. **Restart Vodia trunk** (or reload configuration)
2. **Restart LiveKit agent**
3. **Make test call**
4. **Check logs** for codec negotiation
5. **Assess audio quality**:
   - Is speech clear?
   - Any clipping/distortion?
   - Any dropouts/choppiness?

---

## Reference: SIP Audio Quality Hierarchy

Best to Worst:

1. **Opus** (48kHz, stereo capable) - Not commonly supported by PBX
2. **G.722** (16kHz wideband) - **RECOMMENDED** ✅
3. **PCMU/PCMA** (8kHz narrowband) - Traditional quality ⚠️
4. **G.729** (8kHz, highly compressed) - Avoid if possible ❌

---

## Summary

**Current Status:**
- ✅ Krisp noise cancellation enabled
- ⚠️ Codec likely PCMU/PCMA (8kHz) causing choppy audio
- ⏳ Need to verify and change to G.722

**Next Steps:**
1. Check current codec in SIP logs
2. Enable G.722 on Vodia trunk
3. Test call and verify improvement
4. Optionally try different voice (echo recommended)

**Expected Improvement:**
- With G.722: Audio should be clear and natural
- Network issues would still need separate investigation

---

**Last Updated**: 2025-11-06
**Agent Version**: Realtime API with Krisp BVCTelephony
