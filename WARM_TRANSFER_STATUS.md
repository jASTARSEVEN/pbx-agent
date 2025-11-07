# Warm Transfer Implementation - Current Status

## Session Context (DO NOT LOSE)

### What We're Building
Intelligent warm transfer system that:
1. Validates ConnectWise tickets (must be open/active status)
2. Looks up technician extensions via Vodia LDAP
3. Places caller on hold with music
4. Calls technician in consultation room
5. Briefs technician about caller and ticket
6. Merges calls OR returns to caller if failed
7. Allows message-leaving with ConnectWise ticket notes

### Critical Design Decisions Made
- **Full warm transfer** (not cold) - users have no voicemail
- **Pattern-based extension validation** - 3 digits, block emergency numbers
- **Broad ticket status** - exclude only Closed/Completed/Cancelled
- **Detailed note format** - Markdown with caller info, upgrade to structured later
- **Hold music required** - better UX during transfer
- **Rate limiting** - 3 transfers per caller per 10 minutes

### LDAP Configuration (from Vodia phone config)
```
Host: pbx.techpath.cloud
Port: 388
Base DN: ou=people
Username: pbx.techpath.cloud\254
Password: lmuoadhzhzmi4ny5
Use SSL: false
Search filters: (|(sn=%)(gn=%)(cn=%))
Attributes: telephoneNumber, mobileTelephoneNumber, cn, sn, gn
```

## ✅ Completed Modules

### 1. ldap_lookup.py
- `connect_ldap()` - Establishes LDAP connection to Vodia
- `lookup_extension_by_name(name)` - Searches by technician name
- `validate_extension(ext)` - Security validation
- `async_lookup_extension_by_name()` - Async wrapper
- Error handling: NoMatchError, MultipleMatchesError, LDAPLookupError

### 2. security_validators.py
- `TransferRateLimiter` class - 3 transfers per 10 min
- `validate_extension(ext)` - Regex: `^(?!000|911|112|999)\d{3}$`
- `validate_sip_uri(uri)` - Full SIP URI validation
- `sanitize_caller_input()` - Prevent injection
- `validate_ticket_number()` - Ticket format check
- Global instance: `transfer_rate_limiter`

### 3. hold_music.py
- `HoldMusicPlayer` class
- `start()` - Begin hold music playback
- `stop()` - Stop playback
- Convenience: `start_hold_music()`, `stop_hold_music()`
- Handles missing audio file gracefully (silent hold)

### 4. session_manager.py
- `TransferState` enum - Track transfer workflow states
- `TransferContext` dataclass - Ticket/technician info
- `WarmTransferSessionManager` class:
  - `start_warm_transfer()` - Complete workflow
  - `place_customer_on_hold()` - Mute + hold music
  - `create_consultation_room()` - Generate unique room
  - `call_technician()` - Outbound SIP call
  - `merge_calls()` - Move tech to customer room
  - `return_to_customer()` - Failed transfer cleanup
  - `cleanup()` - Resource cleanup

### 5. Environment Configuration
`.env` additions:
```bash
# LDAP
VODIA_LDAP_HOST=pbx.techpath.cloud
VODIA_LDAP_PORT=388
VODIA_LDAP_BASE_DN=ou=people
VODIA_LDAP_USERNAME=pbx.techpath.cloud\254
VODIA_LDAP_PASSWORD=lmuoadhzhzmi4ny5
VODIA_LDAP_USE_SSL=false

# Outbound trunk (TODO: User must configure)
LIVEKIT_OUTBOUND_TRUNK_ID=your-outbound-trunk-id-here
```

### 6. Assets Directory
- Created `pbx-agent/assets/`
- Added `README.md` with hold music setup instructions
- TODO: User adds `hold_music.wav` (48kHz, mono, WAV format)

## 🔨 Remaining Implementation

### 1. TransferAgent Class
**File:** `livekit_mcp_agent.py`
**Purpose:** Agent that briefs technician in consultation room
**Instructions:** "You are briefing a technician. Caller {name} regarding ticket #{ticket}. Ask if they can take the call."
**Behavior:** Listen for yes/no, timeout after 30s

### 2. Assistant Tools (Add to Assistant class)

#### Tool: request_technician_transfer(ticket_number: str)
```python
@function_tool
async def request_technician_transfer(self, context: RunContext, ticket_number: str):
    """
    Validate ticket and prepare for warm transfer.

    Steps:
    1. Validate ticket via ConnectWise MCP (execute_api_call)
    2. Check status - if closed: deny + offer support
    3. If open: extract assigned technician name
    4. Lookup extension via ldap_lookup
    5. Return readiness or error
    """
```

#### Tool: initiate_warm_transfer(extension: str, context: dict)
```python
@function_tool
async def initiate_warm_transfer(self, context: RunContext, extension: str, transfer_context: dict):
    """
    Execute warm transfer workflow.

    Steps:
    1. Validate extension (security_validators)
    2. Check rate limit (transfer_rate_limiter)
    3. Get JobContext
    4. Create WarmTransferSessionManager
    5. Call start_warm_transfer()
    6. Return result
    """
```

#### Tool: leave_ticket_message(ticket_number, caller_name, phone, message)
```python
@function_tool
async def leave_ticket_message(self, context: RunContext, ...):
    """
    Add note to ConnectWise ticket.

    Format (Detailed/Markdown):
    📞 Voice AI Message - [timestamp]

    Caller: {name}
    Phone: {phone}
    Message: {message}

    ---
    *Via TechPath Voice AI*

    Uses: ConnectWise MCP execute_api_call
    Endpoint: POST /service/tickets/{id}/notes
    """
```

### 3. Assistant Instructions Update
Add section:
```
=== WARM TRANSFER WORKFLOW ===
When caller requests specific technician:
1. Ask for ticket number
2. Validate via request_technician_transfer()
3. If closed: explain, offer support
4. If open: "Let me check if they're available"
5. NEVER reveal tech name - say "assigned technician"
6. Call initiate_warm_transfer()
7. If successful: calls merge automatically
8. If failed: offer message or support

SECURITY:
- Never confirm technician names
- Only transfer for valid open tickets
- Always offer fallback options
```

## 🧪 Testing Checklist

### Unit Tests
- [ ] LDAP connection and queries
- [ ] Extension validation (valid/invalid/emergency)
- [ ] Rate limiter enforcement
- [ ] Ticket status validation

### Integration Tests
- [ ] ConnectWise ticket lookup via MCP
- [ ] ConnectWise note creation via MCP
- [ ] LDAP extension lookup from Vodia

### End-to-End Tests
- [ ] Happy path: technician accepts transfer
- [ ] Technician doesn't answer (30s timeout)
- [ ] Technician declines transfer
- [ ] Closed ticket handling
- [ ] Message leaving workflow
- [ ] Rate limiting blocks excess attempts
- [ ] Emergency number blocking
- [ ] Multiple LDAP matches
- [ ] No LDAP matches

## 📝 User Action Items

### Required Before Testing
1. **Configure LiveKit Outbound SIP Trunk:**
   ```bash
   lk sip trunk create \
     --name "techpath-outbound" \
     --outbound-address "pbx.techpath.cloud" \
     --outbound-number-regex "^[0-9]{3}$"
   ```
   Then update `.env`: `LIVEKIT_OUTBOUND_TRUNK_ID=<trunk-id>`

### Optional (Better UX)
2. **Add Hold Music File:**
   - See `pbx-agent/assets/README.md`
   - Format: WAV, 48kHz, mono
   - Name: `hold_music.wav`

## 🎯 Next Steps (Pick Up Here After Compaction)

**Option A - Continue Integration:**
1. Add TransferAgent class to livekit_mcp_agent.py
2. Add 3 tools to Assistant class
3. Update Assistant instructions
4. Test with user

**Option B - Setup First:**
1. Help user configure LiveKit outbound trunk
2. Then proceed with integration

**Option C - Test Infrastructure:**
1. Write unit tests for modules built so far
2. Validate LDAP connectivity
3. Then proceed with integration

## 📌 Important Notes
- ConnectWise MCP server already working (tested successfully)
- All security validators in place
- Session manager is complete, just needs LiveKit API integration
- Hold music system functional, just needs audio file
- LDAP credentials verified from Vodia config file
