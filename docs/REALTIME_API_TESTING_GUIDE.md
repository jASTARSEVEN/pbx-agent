# OpenAI Realtime API Testing Guide

## 🎯 Purpose

This guide helps you test the newly implemented OpenAI Realtime API configuration to compare performance against the traditional STT+LLM+TTS pipeline.

---

## ✅ Pre-Test Checklist

Before testing, verify:

- [ ] Agent is using Realtime API configuration (lines 380-393 in `livekit_mcp_agent.py`)
- [ ] Traditional pipeline is commented out (lines 372-378)
- [ ] `.env` file has `LIVEKIT_TTS_VOICE=alloy` (or your preferred voice)
- [ ] OpenAI API key is valid and has access to Realtime API
- [ ] Agent starts without errors: `uv run python livekit_mcp_agent.py dev`

---

## 🧪 Test Scenarios

### Test 1: Greeting Latency
**Objective**: Measure time from call answer to first word

**Steps**:
1. Call the agent
2. Start timer when call connects
3. Stop timer when agent starts speaking
4. Record time

**Expected Results**:
- **Realtime API**: < 500ms (should be nearly instant)
- **Traditional Pipeline** (for comparison): 1000-1500ms

**Pass Criteria**: Greeting starts within 500ms

---

### Test 2: Natural Conversation Flow
**Objective**: Verify conversation feels natural and responsive

**Steps**:
1. Call the agent
2. Ask: "I need help with a technical issue"
3. Confirm when agent suggests Support
4. **Before transfer completes**, ask: "Actually, I wanted to ask about billing"

**Expected Results**:
- Agent responds immediately when you finish speaking
- Agent handles topic change gracefully
- No awkward pauses or delays
- Agent suggests Accounts department

**Pass Criteria**: Conversation feels natural with no robotic pauses

---

### Test 3: Interruption Handling
**Objective**: Test if agent stops talking when interrupted

**Steps**:
1. Call the agent
2. Let agent greet you
3. **While agent is still speaking**, start talking over it
4. Say "I need sales" while agent is mid-sentence

**Expected Results**:
- Agent stops immediately when you start speaking
- Agent processes your request without finishing original sentence
- No overlapping speech from agent

**Pass Criteria**: Agent stops within 200ms of your speech starting

---

### Test 4: Call Transfer Functionality
**Objective**: Verify transfers still work with Realtime API

**Steps**:
1. Call the agent
2. Ask to be transferred to Sales
3. Confirm transfer
4. Verify you're connected to extension 301

**Expected Results**:
- Agent confirms department
- Transfer completes successfully
- No timeout errors in logs
- Connected to correct extension

**Pass Criteria**: Transfer completes without errors

---

### Test 5: Emotional Tone Detection (Optional)
**Objective**: Test if Realtime API adapts to caller's tone

**Steps**:
1. Call the agent
2. Speak in a frustrated tone: "I'm having a MAJOR problem with our systems!"
3. Observe agent's response tone

**Expected Results**:
- Agent acknowledges urgency
- Agent's tone becomes more professional/empathetic
- Agent offers immediate transfer to Support

**Pass Criteria**: Agent adapts response based on emotional tone

---

### Test 6: Background Noise Handling
**Objective**: Test VAD threshold in office environment

**Steps**:
1. Call agent from office with normal background noise
2. Have conversation while keyboard typing/mouse clicking nearby
3. Check if agent incorrectly triggers on background sounds

**Expected Results**:
- Agent only responds to your voice
- Background office noise doesn't trigger responses
- No false activations

**Pass Criteria**: Agent ignores background noise, responds only to speech

**Tuning Note**: If agent is too sensitive or not sensitive enough, adjust:
```python
turn_detection=openai.realtime.ServerVAD(
    threshold=0.5,  # Increase (0.6-0.7) if too sensitive
                    # Decrease (0.3-0.4) if not sensitive enough
    silence_duration_ms=500,  # Adjust for faster/slower turn detection
)
```

---

## 📊 Performance Comparison

Use this table to compare Realtime API vs Traditional Pipeline:

| Metric | Traditional Pipeline | Realtime API | Pass? |
|--------|---------------------|--------------|-------|
| Greeting Latency | ~1000-1500ms | Target: <500ms | ⬜ |
| Response Latency | ~500-1000ms | Target: <300ms | ⬜ |
| Interruption Response | ~300-500ms | Target: <200ms | ⬜ |
| Natural Flow (1-5) | ⬜ | Target: 4-5 | ⬜ |
| Transfer Success | ⬜ | Should: ✅ | ⬜ |
| Cost per minute | ~$0.015 | ~$0.30 | N/A |

---

## 🐛 Common Issues & Solutions

### Issue 1: Agent Doesn't Respond
**Symptoms**: Agent joins call but never speaks

**Check**:
1. Logs for "Agent session started"
2. Logs for greeting attempt
3. OpenAI API key permissions

**Solution**: Ensure Realtime API is enabled on your OpenAI account

---

### Issue 2: Too Much Latency (>1s)
**Symptoms**: Realtime API not faster than traditional

**Check**:
1. Network latency to OpenAI servers
2. Server performance (CPU/memory)

**Solution**:
- Try different voice (some are faster)
- Check LiveKit server location vs OpenAI region
- Verify no proxy/VPN adding latency

---

### Issue 3: Agent Interrupts Too Early
**Symptoms**: Agent talks over you before you finish

**Check**: VAD settings in lines 385-389

**Solution**:
```python
turn_detection=openai.realtime.ServerVAD(
    threshold=0.5,
    prefix_padding_ms=300,
    silence_duration_ms=700,  # Increase this (was 500)
)
```

---

### Issue 4: Agent Too Slow to Respond
**Symptoms**: Long pauses after you stop speaking

**Check**: VAD settings

**Solution**:
```python
turn_detection=openai.realtime.ServerVAD(
    threshold=0.5,
    prefix_padding_ms=300,
    silence_duration_ms=300,  # Decrease this (was 500)
)
```

---

### Issue 5: Transfer Still Times Out
**Symptoms**: Same timeout as before

**Check**: This is unrelated to Realtime API - Vodia NOTIFY issue

**Solution**: No change expected - still waiting on Vodia support response

---

## 🎤 Voice Testing

Test different voices by changing `.env`:

```bash
# Professional/Business
LIVEKIT_TTS_VOICE=echo   # Clear, professional
LIVEKIT_TTS_VOICE=alloy  # Neutral, balanced (default)

# Friendly/Warm
LIVEKIT_TTS_VOICE=coral    # Smooth, engaging
LIVEKIT_TTS_VOICE=shimmer  # Warm, friendly

# Other Options
LIVEKIT_TTS_VOICE=sage   # Calm, thoughtful
LIVEKIT_TTS_VOICE=verse  # Energetic, expressive
```

Restart agent after changing voice: `uv run python livekit_mcp_agent.py dev`

---

## 📝 Test Results Template

Copy and fill out after testing:

```
REALTIME API TEST RESULTS
=========================
Date: _____________
Tester: _____________

Test 1 - Greeting Latency: _____ ms [PASS/FAIL]
Test 2 - Natural Flow: [PASS/FAIL]
Test 3 - Interruption: [PASS/FAIL]
Test 4 - Transfers: [PASS/FAIL]
Test 5 - Tone Detection: [PASS/FAIL]
Test 6 - Background Noise: [PASS/FAIL]

Overall Experience Rating (1-5): _____

Issues Encountered:
-
-
-

Notes:
-
-
-

Recommendation: [Keep Realtime / Revert to Traditional]
```

---

## 🔄 Switching Back to Traditional Pipeline

If Realtime API doesn't meet expectations:

1. Open `livekit_mcp_agent.py`
2. Comment out Realtime section (lines 380-393)
3. Uncomment Traditional section (lines 372-378)
4. Restart agent

---

## 📞 Next Steps After Testing

**If Realtime API works well:**
- ✅ Keep current configuration
- Document actual latency numbers
- Consider voice optimization
- Monitor costs vs traditional

**If Realtime API has issues:**
- Switch back to traditional pipeline
- Document specific issues
- Consider hybrid approach (Realtime for some scenarios)
- Re-test after OpenAI updates

**Either way:**
- Continue waiting for Vodia NOTIFY support response
- Prepare for Phase 2: ConnectWise MCP integration
- Gather user feedback on conversation quality

---

**Last Updated**: 2025-11-06
**Status**: Ready for testing
**Configuration**: OpenAI Realtime API with Server VAD
