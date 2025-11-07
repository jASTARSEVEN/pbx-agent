# Phase 1: Department Cold Transfer - Testing Guide

## What Was Implemented

### ✅ Completed Tasks
1. **Updated `.env` file** with department SIP endpoints (both extension and full URI formats)
2. **Implemented three transfer tools**:
   - `transfer_to_sales()` - Extension 301
   - `transfer_to_support()` - Extension 351
   - `transfer_to_accounts()` - Extension 302
3. **Updated agent instructions** with:
   - AI disclosure in greeting
   - Department descriptions and routing logic
   - Hybrid confirmation flow (AI suggests → caller confirms)
   - Clear conversation flow
4. **Added error handling**:
   - Tries extension format first, then falls back to full SIP URI
   - Logs all transfer attempts
   - Provides friendly error messages to callers

### 🔧 Key Features
- **Flexible SIP format**: Automatically tries both `301` and `sip:301@pbx.techpath.cloud`
- **Detailed logging**: All transfer attempts logged to console
- **Graceful error handling**: Caller gets helpful messages if transfer fails
- **Tool use optimization**: Each tool has clear descriptions to help LLM choose correctly

---

## How to Start the Agent

### 1. Navigate to the project directory
```bash
cd "C:\Users\cameron\OneDrive - TechPath Pty Ltd\Desktop\Project\2025 - Projects\Livekit\livekit-cloud\pbx-agent"
```

### 2. Activate your Python virtual environment (if using one)
```bash
# Windows
.venv\Scripts\activate

# Or if using a different venv name
venv\Scripts\activate
```

### 3. Install/update dependencies (if needed)
```bash
pip install livekit-agents livekit-plugins-openai livekit-plugins-deepgram livekit-plugins-silero livekit-plugins-turn-detector
```

### 4. Start the agent
```bash
python livekit_mcp_agent.py start
```

### 5. Look for confirmation messages
You should see:
```
INFO:__main__:Agent session started
INFO:livekit.agents:Worker started
```

---

## Test Scenarios

### Test 1: Transfer to Sales
**Scenario**: Caller wants to purchase new services

**Call Flow**:
1. ☎️ Call the number connected to LiveKit
2. 🤖 Agent: "Thank you for calling TechPath. I'm an AI assistant, how can I help you today?"
3. 👤 You: "I'm interested in purchasing some new IT services"
4. 🤖 Agent: "It sounds like you need help with new services. I recommend transferring you to our Sales team who can assist you with that. Would you like me to transfer you to Sales now?"
5. 👤 You: "Yes please"
6. 🤖 Agent: "Transferring you to our Sales team now. Please hold."
7. ✅ **Expected**: Call is transferred to extension 301

**What to check**:
- [ ] Agent greets with AI disclosure
- [ ] Agent correctly identifies need as Sales
- [ ] Agent asks for confirmation before transferring
- [ ] Transfer completes successfully to extension 301
- [ ] You are connected to the Sales department

**Console logs to look for**:
```
INFO:__main__:Initiating transfer to Sales (extension 301)
INFO:__main__:Attempting transfer to Sales with destination: 301
INFO:__main__:Successfully transferred to Sales: 301
```

---

### Test 2: Transfer to Support
**Scenario**: Caller has a technical issue

**Call Flow**:
1. ☎️ Call the number
2. 🤖 Agent: Greeting
3. 👤 You: "My computer won't start and I need technical help"
4. 🤖 Agent: Suggests Support team
5. 👤 You: "Yes"
6. 🤖 Agent: "Transferring you to our Support team now. Please hold."
7. ✅ **Expected**: Call is transferred to extension 351

**Alternative phrases to try**:
- "I'm having problems with my email"
- "I need a password reset"
- "Our server is down"
- "I can't log in to the system"

**What to check**:
- [ ] Agent correctly identifies technical issue as Support
- [ ] Transfer completes to extension 351
- [ ] You are connected to the Support department

---

### Test 3: Transfer to Accounts
**Scenario**: Caller has a billing question

**Call Flow**:
1. ☎️ Call the number
2. 🤖 Agent: Greeting
3. 👤 You: "I have a question about my invoice"
4. 🤖 Agent: Suggests Accounts team
5. 👤 You: "Yes, transfer me"
6. 🤖 Agent: "Transferring you to our Accounts team now. Please hold."
7. ✅ **Expected**: Call is transferred to extension 302

**Alternative phrases to try**:
- "I need to make a payment"
- "I want to discuss my billing"
- "I have a question about charges on my account"
- "Can I update my payment method?"

**What to check**:
- [ ] Agent correctly identifies as Accounts matter
- [ ] Transfer completes to extension 302
- [ ] You are connected to the Accounts department

---

### Test 4: Ambiguous Request
**Scenario**: Request that could be multiple departments

**Call Flow**:
1. ☎️ Call the number
2. 🤖 Agent: Greeting
3. 👤 You: "I need help"
4. 🤖 Agent: Should ask clarifying questions
5. 👤 You: Provide more details
6. 🤖 Agent: Suggests appropriate department based on details

**What to check**:
- [ ] Agent asks clarifying questions
- [ ] Agent doesn't immediately transfer without understanding needs
- [ ] Agent makes reasonable suggestion based on information given

---

### Test 5: Caller Changes Mind
**Scenario**: Caller declines suggested department

**Call Flow**:
1. ☎️ Call the number
2. 🤖 Agent: Greeting
3. 👤 You: "I need technical support"
4. 🤖 Agent: Suggests Support
5. 👤 You: "Actually, I want to talk about billing instead"
6. 🤖 Agent: Should adapt and suggest Accounts instead

**What to check**:
- [ ] Agent is flexible and adapts to changed request
- [ ] Agent doesn't get confused
- [ ] Agent suggests correct department after clarification

---

### Test 6: Transfer Failure (If Extensions Don't Exist)
**Scenario**: Testing error handling

**What to check in logs**:
```
WARNING:__main__:Transfer attempt failed with 301: [error message]
INFO:__main__:Attempting transfer to Sales with destination: sip:301@pbx.techpath.cloud
```

**Expected behavior**:
- Agent tries extension format first
- If that fails, tries full SIP URI
- If both fail, gives caller a friendly error message
- Caller is told to try calling back or dial extension directly

---

## Debugging Checklist

### If the agent doesn't start:
- [ ] Check Python environment is activated
- [ ] Verify all environment variables in `.env` are set
- [ ] Check LIVEKIT_URL, LIVEKIT_API_KEY, LIVEKIT_API_SECRET are correct
- [ ] Check OPENAI_API_KEY is valid
- [ ] Check DEEPGRAM_API_KEY is valid
- [ ] Look for error messages in console

### If calls don't connect:
- [ ] Verify Vodia PBX trunk to LiveKit is configured
- [ ] Check LiveKit Cloud dispatch rules are set up
- [ ] Verify the phone number is correctly routed
- [ ] Check LiveKit Cloud logs for incoming SIP calls

### If transfers fail:
- [ ] Check console logs for specific error messages
- [ ] Verify extensions 301, 302, 351 exist in Vodia PBX
- [ ] Try calling extensions directly from a phone to confirm they work
- [ ] Check if Vodia PBX supports SIP REFER transfers
- [ ] Look for which format worked: extension or full SIP URI

### If agent doesn't identify department correctly:
- [ ] Check what the LLM is receiving (look at logs)
- [ ] Try being more explicit: "I want to talk to Sales"
- [ ] The LLM should still work reasonably well with natural language

---

## What to Report Back

After testing, please provide:

1. **Which transfers worked**:
   - [ ] Sales (301) - Success/Failed
   - [ ] Support (351) - Success/Failed
   - [ ] Accounts (302) - Success/Failed

2. **Which SIP format worked**:
   - [ ] Extension only (e.g., "301")
   - [ ] Full SIP URI (e.g., "sip:301@pbx.techpath.cloud")
   - [ ] Both worked
   - [ ] Neither worked

3. **Agent behavior**:
   - [ ] Greeting includes AI disclosure
   - [ ] Department identification was accurate
   - [ ] Confirmation flow worked well
   - [ ] Agent was polite and professional

4. **Any errors from console logs**:
   - Please copy/paste any ERROR or WARNING messages

5. **Call quality**:
   - [ ] Audio quality was good
   - [ ] Agent could hear you clearly
   - [ ] You could hear agent clearly
   - [ ] No significant delays

---

## Common Issues & Solutions

### Issue: Agent responds but doesn't call transfer tools
**Solution**: Make sure you confirm the transfer when agent asks. Say "yes", "sure", "go ahead", etc.

### Issue: Transfer happens but goes to wrong extension
**Solution**: Check the .env file - make sure extension numbers are correct

### Issue: Agent transfers immediately without confirming
**Solution**: This shouldn't happen with current instructions. Report this if it does.

### Issue: "Unable to complete transfer" error
**Possible causes**:
1. Extension doesn't exist in Vodia
2. Extension isn't registered/online
3. SIP REFER not enabled in Vodia
4. Network connectivity issue

**Next steps**: Check Vodia PBX configuration and extension status

---

## Next Steps After Testing

Once Phase 1 testing is successful:

1. **Document which SIP format works** - We can remove the fallback logic
2. **Tune agent instructions** if needed based on conversation quality
3. **Begin Phase 2** - HTTP MCP Wrapper for ConnectWise integration
4. **Set up LDAP** configuration for extension lookups

---

## Success Criteria for Phase 1

✅ Phase 1 is complete when:
- [ ] Agent answers calls with proper greeting and AI disclosure
- [ ] Agent correctly identifies department needs (>80% accuracy)
- [ ] Agent confirms before transferring
- [ ] All three department transfers work (Sales, Support, Accounts)
- [ ] Caller is successfully connected to the correct department
- [ ] Error handling works gracefully if transfers fail
- [ ] Logs show clear information about what's happening

---

## Quick Command Reference

```bash
# Start agent
python livekit_mcp_agent.py start

# Stop agent (Ctrl+C in terminal)

# View logs in real-time
# (logs appear in same terminal where agent is running)

# Check environment variables
# Windows PowerShell
Get-Content .env

# Check if extensions exist in Vodia
# (Do this through Vodia PBX web interface)
```

---

Good luck with testing! Report back with results and we'll move to Phase 2! 🚀
