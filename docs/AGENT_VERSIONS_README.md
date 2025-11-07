# Agent Version Guide

This directory contains two versions of the LiveKit voice agent for different Vodia PBX configurations.

## Version Comparison

### 🟢 Current Version (Use This Now)
**File:** `livekit_mcp_agent.py`

**Status:** ✅ Working with current Vodia PBX configuration

**How it works:**
- Uses fire-and-forget for transfer requests
- Doesn't wait for SIP NOTIFY messages
- Returns immediately after sending REFER

**Pros:**
- ✅ Works with current Vodia behavior
- ✅ No timeout errors
- ✅ Transfers complete successfully
- ✅ Fast response time

**Cons:**
- ❌ Cannot detect if transfer actually failed
- ❌ Not RFC 3515 compliant (workaround for Vodia)

**Use when:**
- Vodia is NOT sending NOTIFY messages for REFER transfers (current state)
- You need transfers working right now

---

### 🔵 RFC-Compliant Version (Future Use)
**File:** `livekit_mcp_agent_rfc_compliant.py`

**Status:** ⏳ Ready for when Vodia adds NOTIFY support

**How it works:**
- Properly awaits SIP NOTIFY messages per RFC 3515
- Waits for transfer status confirmation
- Can detect transfer success/failure

**Pros:**
- ✅ RFC 3515 compliant
- ✅ Proper error detection
- ✅ Can distinguish between success/failure
- ✅ Better logging and diagnostics

**Cons:**
- ❌ Will timeout (30 seconds) with current Vodia configuration
- ❌ Doesn't work until Vodia sends NOTIFY messages

**Use when:**
- Vodia support confirms NOTIFY messages are enabled
- You want proper RFC 3515 compliance
- You need to detect transfer failures

---

## Switching Between Versions

### To Run Current Version (Default)
```bash
uv run python livekit_mcp_agent.py dev
```

### To Run RFC-Compliant Version (After Vodia Update)
```bash
uv run python livekit_mcp_agent_rfc_compliant.py dev
```

---

## Technical Differences

### Current Version Transfer Code
```python
# Fire-and-forget - doesn't wait for response
import asyncio
asyncio.create_task(job_ctx.api.sip.transfer_sip_participant(transfer_request))
logger.info(f"Transfer initiated to Sales: {transfer_to}")
return ""
```

### RFC-Compliant Version Transfer Code
```python
# Properly awaits NOTIFY messages per RFC 3515
await job_ctx.api.sip.transfer_sip_participant(transfer_request)
logger.info(f"Successfully transferred to Sales: {transfer_to}")
return ""
```

---

## What We're Waiting For (Vodia Support Ticket)

**Issue:** Vodia PBX accepts REFER requests (202 Accepted) and successfully transfers calls, but doesn't send the required NOTIFY messages per RFC 3515.

**Expected from Vodia:**
1. REFER request → `202 Accepted` ✅ (Working)
2. NOTIFY with `SIP/2.0 100 Trying` ❌ (Missing)
3. NOTIFY with `SIP/2.0 200 OK` ❌ (Missing)
4. BYE to end original call ✅ (Working)

**When Vodia Fixes This:**
1. Test with `livekit_mcp_agent_rfc_compliant.py`
2. Verify no timeout errors
3. Check logs show "Successfully transferred"
4. Rename `livekit_mcp_agent_rfc_compliant.py` to `livekit_mcp_agent.py`
5. Archive the fire-and-forget version

---

## Testing Checklist

### Current Version
- [x] Agent starts successfully
- [x] Greeting is instant
- [x] Transfer request is concise
- [x] Transfer completes without timeout
- [x] Caller connects to correct extension
- [x] No error messages in logs

### RFC-Compliant Version (After Vodia Update)
- [ ] Agent starts successfully
- [ ] Greeting is instant
- [ ] Transfer request is concise
- [ ] Transfer completes without timeout ⚠️ (Will fail until Vodia update)
- [ ] Caller connects to correct extension
- [ ] Logs show "Successfully transferred" (not just "initiated")
- [ ] Can detect transfer failures properly

---

## Questions?

If Vodia support asks for more information:
- Provide `logs/pcap_export.json` (shows missing NOTIFY)
- Provide `logs/sip.log` (LiveKit SIP server logs)
- Provide `logs/agent.log` (timeout errors)
- Reference RFC 3515 (SIP REFER specification)

---

**Last Updated:** 2025-11-06
**Vodia Support Ticket:** Pending response
**Current Active Version:** `livekit_mcp_agent.py` (fire-and-forget)
