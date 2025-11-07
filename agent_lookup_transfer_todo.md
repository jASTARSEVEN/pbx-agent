# Warm Transfer with LDAP Lookup - Implementation Checklist

## Phase 3: LDAP Extension Lookup

### 3.1 Dependencies & Configuration
- [ ] Install ldap3 package: `uv add ldap3`
- [ ] Add LDAP configuration to `.env`
  - [ ] VODIA_LDAP_HOST
  - [ ] VODIA_LDAP_PORT
  - [ ] VODIA_LDAP_BASE_DN
  - [ ] VODIA_LDAP_USERNAME
  - [ ] VODIA_LDAP_PASSWORD
  - [ ] VODIA_LDAP_USE_SSL

### 3.2 Create LDAP Utility Module
- [ ] Create `ldap_lookup.py`
- [ ] Implement `connect_ldap()` function
- [ ] Implement `lookup_extension_by_name(name: str)` function
- [ ] Implement `validate_extension(ext: str)` function
- [ ] Add error handling for multiple/no matches
- [ ] Add async support

### 3.3 Add Extension Lookup Tool
- [ ] Import ldap_lookup in livekit_mcp_agent.py
- [ ] Add `lookup_technician_extension()` tool to Assistant class
- [ ] Add proper error handling with ToolError
- [ ] Test LDAP connectivity

## Phase 4: Warm Transfer Implementation

### 4.1 LiveKit Outbound SIP Trunk Setup
- [ ] Document LiveKit trunk configuration steps
- [ ] Get trunk ID from user
- [ ] Add LIVEKIT_OUTBOUND_TRUNK_ID to `.env`

### 4.2 Hold Music Setup
- [ ] Create `assets/` directory
- [ ] Add hold_music.wav file (or source free music)
- [ ] Create `hold_music.py` module
- [ ] Implement `start_hold_music(room)` function
- [ ] Implement `stop_hold_music(track_id)` function

### 4.3 Session State Manager
- [ ] Create `session_manager.py`
- [ ] Define `TransferState` enum (idle, holding, consulting, merged, failed)
- [ ] Implement `WarmTransferSessionManager` class
  - [ ] `__init__` with state tracking
  - [ ] `place_customer_on_hold()` method
  - [ ] `create_consultation_room()` method
  - [ ] `call_technician(extension)` method
  - [ ] `merge_calls()` method
  - [ ] `return_to_customer()` method
  - [ ] `cleanup()` method

### 4.4 Transfer Agent
- [ ] Create `TransferAgent` class in livekit_mcp_agent.py
- [ ] Define briefing instructions
- [ ] Implement technician acceptance detection
- [ ] Add timeout handling (30 seconds)

### 4.5 ConnectWise Ticket Validation
- [ ] Add `get_ticket_details()` tool using ConnectWise MCP
- [ ] Implement status validation logic (exclude Closed/Completed/Cancelled)
- [ ] Extract assigned technician name from ticket
- [ ] Add error handling for invalid/missing tickets

### 4.6 Ticket Note Creation
- [ ] Implement `add_ticket_note()` tool
- [ ] Use ConnectWise MCP `execute_api_call` to POST /service/tickets/{id}/notes
- [ ] Format note with Detailed (Markdown) template
- [ ] Add timestamp and caller information
- [ ] Handle API errors gracefully

### 4.7 Security & Validation
- [ ] Create `security_validators.py` module
- [ ] Implement `validate_extension(ext)` with regex: `^(?!000|911|112|999)\d{3}$`
- [ ] Implement `TransferRateLimiter` class
  - [ ] Track attempts per caller
  - [ ] 3 transfers max per 10 minutes
  - [ ] Cleanup old attempts
- [ ] Implement `validate_sip_uri(uri)` for full URI validation

### 4.8 Core Workflow Implementation
- [ ] Add `request_technician_transfer(ticket_number)` tool
  - [ ] Validate ticket via ConnectWise
  - [ ] Check ticket status (open vs closed)
  - [ ] If closed: inform caller + offer support
  - [ ] If open: extract technician name
  - [ ] Lookup extension via LDAP
  - [ ] Return transfer readiness status

- [ ] Add `initiate_warm_transfer(extension, context)` tool
  - [ ] Validate extension security
  - [ ] Get JobContext for API access
  - [ ] Place caller on hold (disable audio + start music)
  - [ ] Create consultation room
  - [ ] Call technician via create_sip_participant()
  - [ ] Launch TransferAgent
  - [ ] Wait for acceptance (30s timeout)
  - [ ] If accepted: merge via move_participant()
  - [ ] If declined: return to caller

- [ ] Add `leave_ticket_message(ticket_number, caller_name, phone, message)` tool
  - [ ] Validate ticket exists
  - [ ] Create formatted note
  - [ ] Call ConnectWise MCP
  - [ ] Confirm to caller or handle errors

### 4.9 Error Recovery
- [ ] LDAP lookup failure → graceful fallback
- [ ] Technician no answer → return to caller
- [ ] Technician busy → return to caller
- [ ] Technician declined → return to caller
- [ ] Network errors → return to caller
- [ ] Add comprehensive logging for debugging
- [ ] Ensure caller never gets hung up on

### 4.10 Update Assistant Instructions
- [ ] Add "WARM TRANSFER WORKFLOW" section
- [ ] Add step-by-step transfer instructions
- [ ] Add security/privacy guidelines
- [ ] Add conversation flow examples
- [ ] Update role description to include ticket-based transfers

## Testing

### Unit Testing
- [ ] Test LDAP connection and queries
- [ ] Test extension validation (valid/invalid/emergency)
- [ ] Test rate limiter logic
- [ ] Test ticket status validation

### Integration Testing
- [ ] Test ConnectWise ticket lookup
- [ ] Test ConnectWise note creation
- [ ] Test LDAP extension lookup

### End-to-End Testing
- [ ] Test warm transfer happy path (technician accepts)
- [ ] Test warm transfer - technician doesn't answer
- [ ] Test warm transfer - technician declines
- [ ] Test warm transfer - technician busy
- [ ] Test closed ticket handling
- [ ] Test message leaving workflow
- [ ] Test rate limiting enforcement
- [ ] Test emergency number blocking
- [ ] Test multiple matches in LDAP
- [ ] Test no matches in LDAP

### Security Testing
- [ ] Attempt to call emergency numbers (should be blocked)
- [ ] Attempt to call 4-digit numbers (should be blocked)
- [ ] Attempt excessive transfer requests (rate limit)
- [ ] Verify technician names never disclosed to caller

## Documentation
- [ ] Update CLAUDE.md with warm transfer workflow
- [ ] Document LDAP configuration steps
- [ ] Document LiveKit trunk setup
- [ ] Add troubleshooting guide
- [ ] Create user testing guide

## Notes
- Hold music file source: [Free music or text-to-speech message]
- LiveKit trunk configuration: User will handle Vodia side
- Start with Detailed note format, can enhance to Structured later
- Privacy: Confirm ticket found + status, never reveal tech name to caller
