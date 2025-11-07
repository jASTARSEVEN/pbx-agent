# PBX Voice Agent - TODO List

## 🎯 Current Sprint: Phase 1 - Department Cold Transfer

### SIP Configuration
- [ ] Verify Vodia PBX trunk to LiveKit connectivity
  - [ ] Test inbound call flow
  - [ ] Verify SIP REFER support in Vodia
  - [ ] Document current trunk configuration
- [ ] Document department SIP endpoints
  - [ ] Sales endpoint/extension
  - [ ] Support endpoint/extension
  - [ ] Accounts endpoint/extension
  - [ ] Add to `.env` file

### Agent Implementation
- [ ] Update `livekit_mcp_agent.py` with transfer tools
  - [ ] Create `@function_tool` for `transfer_to_sales()`
  - [ ] Create `@function_tool` for `transfer_to_support()`
  - [ ] Create `@function_tool` for `transfer_to_accounts()`
  - [ ] Implement `TransferSIPParticipant` API calls
  - [ ] Add error handling for failed transfers
- [ ] Update agent instructions
  - [ ] Refine TechPath MSP receptionist persona
  - [ ] Add department routing logic
  - [ ] Implement hybrid confirmation pattern (AI suggests → user confirms)
  - [ ] Add department descriptions for caller guidance
  - [ ] Add fallback responses

### Testing
- [ ] Test basic call flow
  - [ ] Incoming call connects
  - [ ] Agent greeting plays
  - [ ] Agent can hear caller
  - [ ] Caller can hear agent
- [ ] Test department identification
  - [ ] Sales keywords trigger correct suggestion
  - [ ] Support keywords trigger correct suggestion
  - [ ] Accounts keywords trigger correct suggestion
- [ ] Test cold transfers
  - [ ] Transfer to Sales completes
  - [ ] Transfer to Support completes
  - [ ] Transfer to Accounts completes
  - [ ] Caller disconnects after transfer
- [ ] Test edge cases
  - [ ] Caller unclear about department
  - [ ] Caller changes mind
  - [ ] Transfer fails (endpoint unreachable)

---

## 📦 Phase 2: ConnectWise MCP Integration

### HTTP MCP Wrapper Development
- [ ] Create project structure
  - [ ] Create `connectwise-mcp-http-wrapper/` directory
  - [ ] Set up Python virtual environment
  - [ ] Create `requirements.txt` (FastAPI, uvicorn, httpx, mcp)
  - [ ] Create `main.py` FastAPI application
- [ ] Implement MCP endpoints
  - [ ] `POST /mcp/initialize` - Initialize MCP session
  - [ ] `POST /mcp/call_tool` - Execute MCP tool
  - [ ] `GET /mcp/list_tools` - List available tools
  - [ ] `GET /health` - Health check
- [ ] Implement stdio management
  - [ ] Subprocess spawning for ConnectWise MCP
  - [ ] stdio message protocol handling
  - [ ] Connection pooling/reuse
  - [ ] Process lifecycle management
- [ ] Error handling
  - [ ] Subprocess failures
  - [ ] MCP protocol errors
  - [ ] Timeout handling
  - [ ] Logging configuration

### ConnectWise MCP Setup
- [ ] Install ConnectWise MCP
  - [ ] Clone repository
  - [ ] Install dependencies
  - [ ] Build if necessary
- [ ] Configure ConnectWise credentials
  - [ ] Set `CONNECTWISE_API_URL`
  - [ ] Set `CONNECTWISE_COMPANY_ID`
  - [ ] Set `CONNECTWISE_PUBLIC_KEY`
  - [ ] Set `CONNECTWISE_PRIVATE_KEY`
  - [ ] Set `CONNECTWISE_AUTH_PREFIX`
- [ ] Test ConnectWise MCP standalone
  - [ ] Test via Claude Desktop config
  - [ ] Verify API connectivity
  - [ ] Test ticket search
  - [ ] Test ticket details
  - [ ] Test company search

### Integration with Agent
- [ ] Update agent configuration
  - [ ] Add MCP server URL to `AgentSession`
  - [ ] Install `livekit-agents[mcp]` dependencies
  - [ ] Test MCP tool discovery
- [ ] Create ticket lookup wrapper tool
  - [ ] `@function_tool` for `lookup_ticket_by_number()`
  - [ ] Parse ticket owner information
  - [ ] Format ticket details for context
  - [ ] Error handling for ticket not found
- [ ] Update agent instructions
  - [ ] Add ticket lookup capabilities
  - [ ] Add ticket number collection flow
  - [ ] Add validation for ticket formats

### Testing
- [ ] Test HTTP wrapper standalone
  - [ ] Start wrapper server
  - [ ] Test health endpoint
  - [ ] Test tool listing
  - [ ] Test tool execution with curl/httpx
- [ ] Test agent integration
  - [ ] Agent discovers MCP tools
  - [ ] Agent can call ticket lookup
  - [ ] Ticket data returned correctly
  - [ ] Error handling works

---

## 🔍 Phase 3: LDAP Extension Lookup

### Vodia PBX LDAP Configuration
- [ ] Document LDAP settings
  - [ ] LDAP server address
  - [ ] Port number
  - [ ] Base DN
  - [ ] Bind credentials
  - [ ] User object structure
  - [ ] Extension field name
- [ ] Test LDAP connectivity
  - [ ] Use ldapsearch to verify
  - [ ] Test with Python ldap3
  - [ ] Map ConnectWise names to LDAP attributes

### LDAP Lookup Tool
- [ ] Install dependencies
  - [ ] Add ldap3 to requirements
- [ ] Create `@function_tool` for `lookup_extension_by_name()`
  - [ ] Implement LDAP connection
  - [ ] Implement search query
  - [ ] Handle multiple matches
  - [ ] Extract extension number
  - [ ] Add connection pooling
  - [ ] Add caching layer
- [ ] Error handling
  - [ ] LDAP connection failures
  - [ ] User not found
  - [ ] Multiple users with same name
  - [ ] Invalid credentials

### Testing
- [ ] Test LDAP connection
- [ ] Test user lookups
  - [ ] Lookup by full name
  - [ ] Lookup by partial name
  - [ ] Handle not found
  - [ ] Handle multiple matches
- [ ] Test integration with ticket lookup
  - [ ] Get ticket owner from ConnectWise
  - [ ] Lookup owner's extension via LDAP
  - [ ] End-to-end flow

---

## 🔄 Phase 4: Warm Transfer Implementation

### Infrastructure Setup
- [ ] Create `TransferAgent` class
  - [ ] Initialize with conversation context
  - [ ] Configure for consultation purpose
  - [ ] Add context summarization logic
- [ ] Implement session management
  - [ ] Create state tracking class
  - [ ] Define caller states
  - [ ] Define extension states
  - [ ] Add state transition logic
- [ ] Create consultation room helpers
  - [ ] Token generation function
  - [ ] Room creation function
  - [ ] Participant move function
- [ ] Implement hold functionality
  - [ ] Disable audio input/output
  - [ ] Add hold music playback
  - [ ] Resume audio function

### Warm Transfer Tool
- [ ] Create `@function_tool` for `transfer_to_extension()`
- [ ] Implement workflow steps
  - [ ] Collect ticket number from caller
  - [ ] Validate ticket number format
  - [ ] Lookup ticket in ConnectWise
  - [ ] Extract ticket owner name
  - [ ] LDAP lookup for extension
  - [ ] Place caller on hold
  - [ ] Generate consultation room token
  - [ ] Create consultation room
  - [ ] Dial extension via `CreateSIPParticipant`
  - [ ] Wait for answer with timeout
  - [ ] Start `TransferAgent` for consultation
  - [ ] Provide context to extension owner
  - [ ] Move extension owner to caller room
  - [ ] Optional introduction
  - [ ] Disconnect agents
- [ ] Implement failure handling
  - [ ] Extension doesn't answer timeout
  - [ ] Extension rejects call
  - [ ] Return to caller flow
  - [ ] Offer alternative (department transfer)
  - [ ] Log failure reasons

### Agent Instructions
- [ ] Update main agent instructions
  - [ ] Add ticket number collection
  - [ ] Add direct extension transfer option
  - [ ] Add context gathering prompts
  - [ ] Add transfer failure handling
- [ ] Create `TransferAgent` instructions
  - [ ] Greeting for extension owner
  - [ ] Context summary format
  - [ ] Ticket details presentation
  - [ ] Caller issue explanation

### Testing
- [ ] Test warm transfer happy path
  - [ ] Collect ticket number
  - [ ] Lookup ticket successfully
  - [ ] Find extension owner
  - [ ] Extension answers
  - [ ] Context provided correctly
  - [ ] Caller and owner connected
  - [ ] Agents disconnect
- [ ] Test failure scenarios
  - [ ] Invalid ticket number
  - [ ] Ticket not found
  - [ ] Owner has no extension
  - [ ] Extension doesn't answer
  - [ ] Extension busy
  - [ ] Extension rejects
- [ ] Test user experience
  - [ ] Hold music plays
  - [ ] Caller informed of progress
  - [ ] Appropriate wait times
  - [ ] Clear status updates

---

## 🚀 Phase 5: Production Readiness

### Error Handling & Resilience
- [ ] Add comprehensive logging
  - [ ] Structured logging format
  - [ ] Log all API calls
  - [ ] Log state transitions
  - [ ] Log errors with context
- [ ] Implement retry logic
  - [ ] ConnectWise API retries
  - [ ] LDAP connection retries
  - [ ] SIP operation retries
- [ ] Add health checks
  - [ ] Agent health endpoint
  - [ ] MCP wrapper health check
  - [ ] LDAP connectivity check
  - [ ] ConnectWise API check
- [ ] Graceful degradation
  - [ ] Department transfers work if ConnectWise down
  - [ ] Cache LDAP results
  - [ ] Fallback options for failures

### Security
- [ ] Secure credential management
  - [ ] All secrets in environment variables
  - [ ] No hardcoded credentials
  - [ ] Use secrets manager if available
- [ ] Network security
  - [ ] HTTPS for MCP wrapper
  - [ ] LDAPS for LDAP connections
  - [ ] Secure SIP signaling
- [ ] Input validation
  - [ ] Sanitize ticket numbers
  - [ ] Validate extension numbers
  - [ ] Prevent injection attacks
- [ ] Rate limiting
  - [ ] Limit API calls per session
  - [ ] Prevent MCP abuse

### Performance Optimization
- [ ] Add caching
  - [ ] Cache ticket lookups (5 min TTL)
  - [ ] Cache LDAP results (15 min TTL)
  - [ ] Cache department endpoints
- [ ] Optimize LLM usage
  - [ ] Minimize token usage
  - [ ] Use appropriate model for tasks
  - [ ] Stream responses
- [ ] Profile performance
  - [ ] Identify slow operations
  - [ ] Optimize database queries
  - [ ] Reduce latency
- [ ] Load testing
  - [ ] Test concurrent calls
  - [ ] Measure response times
  - [ ] Identify bottlenecks

### Documentation
- [ ] Create deployment guide
  - [ ] Installation steps
  - [ ] Configuration guide
  - [ ] Service setup
- [ ] Document environment variables
  - [ ] Required vs optional
  - [ ] Default values
  - [ ] Example values
- [ ] Create troubleshooting guide
  - [ ] Common issues
  - [ ] Debug steps
  - [ ] Log analysis
- [ ] Document call flows
  - [ ] Sequence diagrams
  - [ ] State diagrams
  - [ ] Decision trees
- [ ] Add inline documentation
  - [ ] Function docstrings
  - [ ] Type hints
  - [ ] Code comments

### Deployment
- [ ] Create deployment artifacts
  - [ ] Dockerfile for agent
  - [ ] Dockerfile for MCP wrapper
  - [ ] docker-compose.yml
  - [ ] systemd service files
- [ ] Configure service management
  - [ ] Auto-restart on failure
  - [ ] Startup order dependencies
  - [ ] Resource limits
- [ ] Set up logging
  - [ ] Log rotation
  - [ ] Log aggregation
  - [ ] Log retention
- [ ] Create backup procedures
  - [ ] Configuration backup
  - [ ] State backup if needed
  - [ ] Restore procedures
- [ ] Deploy to production
  - [ ] Staging deployment
  - [ ] Smoke tests
  - [ ] Production deployment
  - [ ] Monitor for issues

---

## 🎁 Future Enhancements (Backlog)

### Advanced Features
- [ ] Voicemail capability
- [ ] Callback scheduling
- [ ] Multi-language support
- [ ] Admin dashboard
- [ ] Analytics and reporting
- [ ] Caller authentication via PIN
- [ ] Create tickets from calls
- [ ] Queue management
- [ ] Business hours awareness
- [ ] Emergency escalation

### ConnectWise Enhancements
- [ ] Search tickets by phone number
- [ ] Update ticket notes with call summary
- [ ] Create new tickets
- [ ] Link call recordings to tickets
- [ ] Show ticket priority
- [ ] Access service board configs

---

## 📊 Progress Tracking

### Phase 1: Department Cold Transfer
**Status**: ✅ IMPLEMENTATION COMPLETE - READY FOR TESTING
**Progress**: 20/20 implementation tasks complete, 0/testing tasks started
**Target**: Week 1
**Last Updated**: 2025-11-05

### Phase 2: ConnectWise MCP
**Status**: Not Started
**Progress**: 0/23 tasks
**Target**: Week 2-3

### Phase 3: LDAP Lookup
**Status**: Not Started
**Progress**: 0/12 tasks
**Target**: Week 3

### Phase 4: Warm Transfer
**Status**: Not Started
**Progress**: 0/26 tasks
**Target**: Week 4-5

### Phase 5: Production
**Status**: Not Started
**Progress**: 0/34 tasks
**Target**: Week 6

---

## 🔥 Quick Start Checklist

### Phase 1 Implementation: ✅ COMPLETE

1. [x] Verify Vodia PBX connectivity to LiveKit
2. [x] Document your department SIP endpoints (301, 302, 351)
3. [x] Update `.env` file with all credentials
4. [x] Install Python dependencies
5. [x] Implement all three transfer tools (Sales, Support, Accounts)
6. [x] Add comprehensive security guardrails
7. [x] Fix `get_job_context()` API usage errors

### Phase 1 Testing: ⏳ PENDING USER TESTING

1. [ ] Start agent: `uv run python livekit_mcp_agent.py console`
2. [ ] Verify agent starts without errors
3. [ ] Test basic call reception and greeting
4. [ ] Test transfer to Sales (extension 301)
5. [ ] Test transfer to Support (extension 351)
6. [ ] Test transfer to Accounts (extension 302)
7. [ ] Run security guardrail tests (see SECURITY_TESTING_GUIDE.md)
8. [ ] Document which SIP format works (extension vs full URI)
9. [ ] Report any bugs or issues found
10. [ ] Tune agent instructions if needed based on results

---

## 📝 Notes

- Keep MCP wrapper as separate service for easier debugging
- Start simple with cold transfers before complex warm transfers
- Test each phase thoroughly before moving to next
- Document Vodia-specific configurations as you discover them
- Consider using Docker Compose for local development environment
