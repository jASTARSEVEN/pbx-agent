# OpenAI Realtime API vs Traditional Pipeline

## Overview

The agent now supports two different voice pipeline configurations. You can easily switch between them in `livekit_mcp_agent.py`.

---

## Pipeline Comparison

### Traditional Pipeline (Commented Out)

```
Caller Voice → Deepgram STT → Text → GPT-4o LLM → Text → OpenAI TTS → Agent Voice
```

**Components:**
- **Deepgram STT**: Converts speech to text
- **OpenAI GPT-4o**: Processes text and generates responses
- **OpenAI TTS**: Converts text back to speech
- **Silero VAD**: Detects when user starts/stops speaking

**Characteristics:**
- ✅ More control over each component
- ✅ Can swap out individual pieces (use different STT, TTS, LLM)
- ✅ Easier debugging (can see text at each step)
- ❌ Higher latency (3 separate API calls)
- ❌ Less natural interruptions
- ❌ Can't detect tone/emotion in voice

**Cost:** ~$0.015 per minute (Deepgram + GPT-4o + TTS)

---

### Realtime API (Currently Active)

```
Caller Voice → GPT-4o Realtime → Agent Voice
```

**Components:**
- **GPT-4o Realtime**: Single model handles everything (STT + LLM + TTS)
- **Built-in VAD**: Server-side or semantic voice activity detection

**Characteristics:**
- ✅ Much lower latency (single end-to-end model)
- ✅ Natural conversation flow
- ✅ Better interruption handling
- ✅ Understands tone and emotion
- ✅ More human-like responses
- ❌ Less control over individual components
- ❌ All-or-nothing approach
- ❌ Harder to debug (no intermediate text)

**Cost:** ~$0.06 per minute (input) + ~$0.24 per minute (output) = ~$0.30/min total

---

## Key Differences

| Feature | Traditional Pipeline | Realtime API |
|---------|---------------------|--------------|
| **Latency** | 500-1500ms | 200-500ms |
| **Interruptions** | Can be choppy | Very natural |
| **Tone Detection** | ❌ No | ✅ Yes |
| **Component Control** | ✅ Full | ❌ Limited |
| **Cost** | ~$0.015/min | ~$0.30/min |
| **Debugging** | ✅ Easy | ❌ Harder |
| **Voice Quality** | Good | Excellent |
| **Setup Complexity** | Higher | Lower |

---

## Voice Options

### Realtime API Voices
Available voices for the Realtime API (set in `.env` as `LIVEKIT_TTS_VOICE`):

- **alloy** - Neutral, balanced (default)
- **echo** - Clear, professional
- **shimmer** - Warm, friendly
- **coral** - Smooth, engaging
- **sage** - Calm, thoughtful
- **verse** - Energetic, expressive

Currently using: **alloy** (from `.env`)

---

## Configuration Settings

### Traditional Pipeline Configuration
```python
session = AgentSession(
    stt=deepgram.STT(model="nova-2", language="en"),
    llm=openai.LLM(model="gpt-4o", temperature=0.7),
    tts=openai.TTS(model="tts-1", voice="alloy"),
    vad=silero.VAD.load(),
)
```

### Realtime API Configuration (Current)
```python
from openai.types.beta.realtime.session import TurnDetection

session = AgentSession(
    llm=openai.realtime.RealtimeModel(
        voice="alloy",              # Voice selection
        temperature=0.8,            # 0.6-1.2 range (vs 0-2 for traditional)
        turn_detection=TurnDetection(
            type="server_vad",
            threshold=0.5,          # Higher = requires louder audio
            prefix_padding_ms=300,  # Audio before speech detection
            silence_duration_ms=500, # Silence duration to detect end
            create_response=True,
            interrupt_response=True,
        ),
    ),
)
```

---

## Turn Detection Comparison

### Traditional Pipeline
- Uses **Silero VAD** (Voice Activity Detection)
- Detects pauses in audio only
- Fixed threshold
- Can interrupt mid-sentence

### Realtime API - Server VAD (Current)
- Built into the model
- Configurable threshold and timing
- Better at detecting natural pauses
- Less likely to interrupt

### Realtime API - Semantic VAD (Available)
```python
from openai.types.beta.realtime.session import TurnDetection

turn_detection=TurnDetection(
    type="semantic_vad",
    eagerness="auto",  # Options: low, medium, high, auto
    create_response=True,
    interrupt_response=True,
)
```
- Uses words/context to detect end of speech
- Much better at avoiding mid-sentence interrupts
- Slightly higher latency but more natural

---

## When to Use Each

### Use Traditional Pipeline When:
- ❌ **Not recommended for this use case** - Realtime is better for telephony
- You need very specific TTS voices not in Realtime
- You need to log/analyze all intermediate text
- Budget is extremely tight
- You need to use non-OpenAI components

### Use Realtime API When:
- ✅ **RECOMMENDED** - Natural phone conversations
- You want the lowest possible latency
- Natural conversation flow is critical
- You need better interruption handling
- You want emotion/tone detection
- Phone/voice is the primary interface

---

## Performance Tips

### For Realtime API:

1. **Adjust VAD Threshold for Environment**
   - Quiet office: `threshold=0.3`
   - Normal office: `threshold=0.5` (current)
   - Noisy environment: `threshold=0.7`

2. **Tune Silence Detection**
   - Faster responses: `silence_duration_ms=300`
   - More patient (less interruptions): `silence_duration_ms=700`
   - Current: `500ms` (balanced)

3. **Choose Right Voice**
   - Professional/Business: `echo` or `alloy`
   - Friendly/Warm: `coral` or `shimmer`
   - Current: `alloy`

4. **Adjust Eagerness (if using Semantic VAD)**
   - Quick responses: `eagerness="high"`
   - Let users think: `eagerness="low"`
   - Balanced: `eagerness="auto"` (default)

---

## Switching Between Pipelines

### To Switch Back to Traditional Pipeline:
1. Open `livekit_mcp_agent.py`
2. Comment out the Realtime API section (lines 380-393)
3. Uncomment the Traditional Pipeline section (lines 372-378)
4. Restart the agent

### To Test Different Realtime Settings:
Just edit the `RealtimeModel()` parameters in lines 382-389

---

## Testing Recommendations

### Test Cases for Realtime API:
1. **Latency Test**: Time from "transfer me to sales" to agent response
   - Expected: < 500ms
   - Traditional: 1000-1500ms

2. **Interruption Test**: Talk over the agent mid-sentence
   - Expected: Agent stops immediately and listens
   - Traditional: May continue speaking for a moment

3. **Natural Conversation**: Multiple back-and-forth exchanges
   - Expected: Feels like talking to a person
   - Traditional: May feel more robotic

4. **Background Noise**: Test with office sounds
   - Adjust `threshold` if too sensitive or not sensitive enough

5. **Emotion Detection**: Use frustrated or happy tone
   - Realtime should adapt response style
   - Traditional won't notice tone

---

## Cost Considerations

### Estimated Costs (per 100 calls, avg 2 min each)

**Traditional Pipeline:**
- 200 minutes × $0.015/min = **$3.00**

**Realtime API:**
- 200 minutes × $0.30/min = **$60.00**

**Cost Difference:** 20x more expensive

**However:**
- Much better customer experience
- Fewer missed transfers due to better understanding
- More natural conversation = less frustration
- Potential for shorter calls due to better comprehension

**Recommendation:** Use Realtime API for production - the improved UX is worth the cost for a reception/transfer use case.

---

## Current Configuration

✅ **Active:** OpenAI Realtime API with configurable mode

### Mode Selection (in `.env`)

**`REALTIME_MODE=full`** (Default - Fastest)
- Realtime API handles both speech understanding AND audio output
- Lowest latency (~200-500ms)
- May have choppy audio on some telephony setups
- Built-in TTS

**`REALTIME_MODE=hybrid`** (Best Audio Quality)
- Realtime API for speech understanding
- Separate OpenAI TTS for audio output
- Slightly higher latency (~500-800ms)
- Crystal clear audio (same as traditional pipeline)
- Better for telephony

### Common Settings (Both Modes)
- Voice: `alloy` (from `.env`)
- Temperature: `0.8`
- Turn Detection: Server VAD
- Threshold: `0.5`
- Silence Duration: `500ms`

---

**Last Updated:** 2025-11-06
**Agent Version:** Realtime API with fire-and-forget transfers (Vodia workaround)
