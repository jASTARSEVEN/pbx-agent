# PBX Voice Agent Implementation Plan

## Project Overview
Build a LiveKit voice agent integrated with Vodia PBX that can:
- Answer incoming phone calls
- Handle department transfers (cold transfer)
- Handle direct extension transfers (warm transfer with ConnectWise ticket lookup)
- Integrate with ConnectWise Manage via MCP for ticket and owner information
- Perform LDAP lookups against PBX for extension numbers

## Infrastructure
- **PBX**: Vodia PBX (already configured)
- **SIP Provider**: Existing trunk to LiveKit
- **Transfer Strategy**: Hybrid (cold for departments, warm for direct extensions)
- **Routing Logic**: AI suggests department, confirms with caller

---

## Phase 1: Basic Phone Agent with Cold Transfer to Departments

### Goal
Get a working voice agent that can receive calls and transfer to departments (Sales, Support, Accounts)

### Tasks

#### 1.1 Verify SIP Configuration
- [ ] Verify existing Vodia PBX trunk to LiveKit is working
- [ ] Test inbound call routing to LiveKit rooms
- [ ] Document SIP endpoints for each department:
  - Sales: `sip:sales@your-vodia-pbx.com` (or extension number)
  - Support: `sip:support@your-vodia-pbx.com`
  - Accounts: `sip:accounts@your-vodia-pbx.com`
- [ ] Verify Vodia PBX supports SIP REFER for cold transfers

#### 1.2 Update Agent with Department Transfer Tools
- [ ] Create `transfer_to_sales()` function tool
- [ ] Create `transfer_to_support()` function tool
- [ ] Create `transfer_to_accounts()` function tool
- [ ] Implement `TransferSIPParticipant` API calls
- [ ] Add error handling for failed transfers
- [ ] Test each department transfer

#### 1.3 Enhance Agent Instructions
- [ ] Update agent persona for TechPath IT MSP receptionist
- [ ] Add department identification logic to instructions
- [ ] Implement hybrid confirmation flow:
  - Agent identifies likely department from conversation
  - Agent asks caller to confirm department choice
  - Agent explains what each department handles
- [ ] Add fallback responses if caller is unsure

#### 1.4 Testing
- [ ] Test call flow: greeting → needs identification → department suggestion → confirmation → transfer
- [ ] Test each department transfer path
- [ ] Test edge cases (unclear requests, multiple department needs, wrong department)
- [ ] Verify caller is disconnected after cold transfer completes

**Deliverable**: Working phone agent that can transfer to departments via cold transfer

---

## Phase 2: HTTP MCP Wrapper for ConnectWise Manage

### Goal
Create an HTTP gateway to expose ConnectWise MCP tools to LiveKit agent

### Tasks

#### 2.1 Create HTTP MCP Server
- [ ] Set up new Python project/directory: `connectwise-mcp-http-wrapper/`
- [ ] Install dependencies: FastAPI, uvicorn, httpx, mcp SDK
- [ ] Create FastAPI application with MCP endpoints:
  - `POST /mcp/initialize` - Start MCP session
  - `POST /mcp/call_tool` - Execute MCP tool
  - `GET /mcp/list_tools` - List available tools
  - `GET /health` - Health check endpoint
- [ ] Implement stdio subprocess management for ConnectWise MCP
- [ ] Handle MCP protocol translation (HTTP ↔ stdio)
- [ ] Add connection pooling for subprocess management
- [ ] Implement error handling and logging

#### 2.2 Configure ConnectWise MCP
- [ ] Clone/install ConnectWise MCP: `https://github.com/jasondsmith72/CWM-API-Gateway-MCP`
- [ ] Set up environment variables:
  - `CONNECTWISE_API_URL`
  - `CONNECTWISE_COMPANY_ID`
  - `CONNECTWISE_PUBLIC_KEY`
  - `CONNECTWISE_PRIVATE_KEY`
  - `CONNECTWISE_AUTH_PREFIX`
- [ ] Test ConnectWise MCP standalone (via Claude Desktop config)
- [ ] Verify API connectivity to ConnectWise Manage
- [ ] Test key tools: search tickets, get ticket details, search companies

#### 2.3 Integrate HTTP Wrapper with Agent
- [ ] Update `livekit_mcp_agent.py` to use HTTP MCP wrapper:
  ```python
  mcp_servers=[
      mcp.MCPServerHTTP(url="http://localhost:8089/mcp")
  ]
  ```
- [ ] Start HTTP wrapper as background service
- [ ] Test MCP tool discovery from agent
- [ ] Verify agent can call ConnectWise tools

#### 2.4 Create Ticket Lookup Tool
- [ ] Create `lookup_ticket_by_number()` function tool that wraps MCP
- [ ] Extract ticket owner information
- [ ] Format ticket details for agent context
- [ ] Add error handling for ticket not found
- [ ] Test ticket lookup flow

**Deliverable**: HTTP MCP wrapper running on port 8089, agent can query ConnectWise tickets

---

## Phase 3: LDAP Integration for Extension Lookup

### Goal
Enable agent to lookup user extensions from Vodia PBX via LDAP

### Tasks

#### 3.1 Vodia PBX LDAP Configuration
- [ ] Document Vodia PBX LDAP settings:
  - LDAP server address
  - Port (usually 389 or 636 for LDAPS)
  - Base DN for user search
  - Bind credentials (if required)
  - User object attributes (extension number field)
- [ ] Test LDAP connectivity using ldapsearch or Python ldap3
- [ ] Map ticket owner name format to LDAP user attributes

#### 3.2 Create LDAP Lookup Tool
- [ ] Install ldap3 Python library
- [ ] Create `lookup_extension_by_name()` function tool
- [ ] Implement LDAP search logic:
  - Search by full name (from ticket owner)
  - Handle multiple matches
  - Extract extension number
  - Return formatted result
- [ ] Add caching for frequently looked up users
- [ ] Add error handling for LDAP failures
- [ ] Test with various name formats

**Deliverable**: Agent can lookup user extensions from Vodia PBX by name

---

## Phase 4: Warm Transfer to Direct Extensions

### Goal
Implement warm transfer workflow for direct extension transfers with ticket context

### Tasks

#### 4.1 Implement Warm Transfer Infrastructure
- [ ] Create `TransferAgent` class for consultation phase
- [ ] Implement session state management:
  - Caller states: `active`, `on_hold`, `transferred`, `disconnected`
  - Extension states: `inactive`, `ringing`, `consulting`, `connected`, `rejected`
- [ ] Create consultation room management
- [ ] Implement hold music functionality
- [ ] Add token generation for consultation rooms

#### 4.2 Create Warm Transfer Tool
- [ ] Create `transfer_to_extension()` function tool
- [ ] Implement workflow steps:
  1. Verify caller has ticket number
  2. Lookup ticket in ConnectWise
  3. Extract ticket owner name
  4. LDAP lookup for owner extension
  5. Place caller on hold
  6. Create consultation room
  7. Dial extension via `CreateSIPParticipant`
  8. Wait for answer (`wait_until_answered=True`)
  9. Transfer agent provides context to extension owner
  10. Move extension owner to caller room via `MoveParticipant`
  11. Optionally introduce caller and owner
  12. Disconnect both agents
- [ ] Add timeout handling if extension doesn't answer
- [ ] Add fallback to department if extension unavailable
- [ ] Return to caller with status update if transfer fails

#### 4.3 Update Agent Instructions
- [ ] Add ticket number collection flow
- [ ] Add validation for ticket number format
- [ ] Add context gathering before transfer (caller issue summary)
- [ ] Add instructions for handling transfer failures
- [ ] Add alternative options if owner unavailable

#### 4.4 Testing
- [ ] Test full warm transfer flow with valid ticket
- [ ] Test ticket not found scenario
- [ ] Test owner has no extension
- [ ] Test extension doesn't answer
- [ ] Test extension rejects call
- [ ] Verify hold music plays during consultation
- [ ] Verify context is properly passed to extension owner
- [ ] Test caller experience during entire flow

**Deliverable**: Working warm transfer to direct extensions with ConnectWise ticket lookup

---

## Phase 5: Polish & Production Readiness

### Goal
Prepare system for production deployment

### Tasks

#### 5.1 Error Handling & Resilience
- [ ] Add comprehensive error logging
- [ ] Implement retry logic for API calls
- [ ] Add health checks for all services
- [ ] Create monitoring alerts
- [ ] Add graceful degradation (e.g., if ConnectWise down, still allow department transfers)

#### 5.2 Security
- [ ] Secure all API credentials in environment variables
- [ ] Use HTTPS for MCP wrapper (if needed)
- [ ] Implement LDAP connection security (LDAPS)
- [ ] Add rate limiting to prevent abuse
- [ ] Sanitize user inputs

#### 5.3 Performance Optimization
- [ ] Add caching for frequently accessed data
- [ ] Optimize LDAP query performance
- [ ] Minimize LLM token usage
- [ ] Profile and optimize slow operations
- [ ] Load test with multiple concurrent calls

#### 5.4 Documentation
- [ ] Create deployment guide
- [ ] Document environment variables
- [ ] Create troubleshooting guide
- [ ] Document call flow diagrams
- [ ] Add inline code documentation

#### 5.5 Deployment
- [ ] Set up systemd services or Docker containers
- [ ] Configure auto-restart on failure
- [ ] Set up log rotation
- [ ] Create backup configuration
- [ ] Deploy to production environment

**Deliverable**: Production-ready PBX voice agent system

---

## Future Enhancements (Backlog)

### Advanced Features
- [ ] Add voicemail capability if all options fail
- [ ] Implement callback scheduling
- [ ] Add multi-language support
- [ ] Create admin dashboard for monitoring calls
- [ ] Add analytics and reporting
- [ ] Implement caller authentication via PIN
- [ ] Add ability to create tickets from phone calls
- [ ] Implement queue management for busy departments
- [ ] Add business hours awareness
- [ ] Implement emergency escalation paths

### ConnectWise Integration Enhancements
- [ ] Search tickets by caller phone number
- [ ] Update ticket notes with call summary
- [ ] Create new tickets from calls
- [ ] Link call recordings to tickets
- [ ] Show ticket priority in transfer context
- [ ] Access service board configurations

---

## Technical Architecture

```
┌─────────────┐
│   Caller    │
│  (Phone)    │
└──────┬──────┘
       │ SIP
       ▼
┌──────────────────────────────┐
│      Vodia PBX              │
│  - Trunk to LiveKit         │
│  - Department Extensions    │
│  - LDAP User Directory      │
└──────┬───────────────────────┘
       │ SIP
       ▼
┌─────────────────────────────────────────────┐
│        LiveKit Agent Worker                 │
│                                             │
│  ┌───────────────────────────────────────┐ │
│  │  Assistant (Main Agent)               │ │
│  │  - Greet caller                       │ │
│  │  - Identify needs                     │ │
│  │  - Suggest department (hybrid)        │ │
│  │  - Collect ticket numbers             │ │
│  └───────────────────────────────────────┘ │
│                                             │
│  ┌───────────────────────────────────────┐ │
│  │  TransferAgent (Consultation)         │ │
│  │  - Provide ticket context             │ │
│  │  - Summarize caller issue             │ │
│  │  - Complete warm transfer             │ │
│  └───────────────────────────────────────┘ │
│                                             │
│  Tools:                                    │
│  - transfer_to_sales()                     │
│  - transfer_to_support()                   │
│  - transfer_to_accounts()                  │
│  - transfer_to_extension()                 │
│  - lookup_ticket_by_number() ──┐          │
│  - lookup_extension_by_name() ─┼──┐       │
└────────────────────────────────┼──┼───────┘
                                 │  │
              ┌──────────────────┘  │
              ▼                     │
    ┌──────────────────────┐       │
    │ HTTP MCP Wrapper     │       │
    │ (Port 8089)          │       │
    │ - FastAPI Server     │       │
    │ - stdio Management   │       │
    └──────┬───────────────┘       │
           │ stdio                 │
           ▼                       │
    ┌──────────────────────┐       │
    │ ConnectWise MCP      │       │
    │ - Ticket Search      │       │
    │ - Ticket Details     │       │
    │ - Company Lookup     │       │
    │ - Service Boards     │       │
    └──────────────────────┘       │
                                   │
              ┌────────────────────┘
              ▼
    ┌──────────────────────┐
    │ LDAP Service         │
    │ - Vodia PBX LDAP     │
    │ - User Lookup        │
    │ - Extension Mapping  │
    └──────────────────────┘
```

---

## Environment Variables Required

```bash
# LiveKit Configuration
LIVEKIT_URL=wss://your-livekit-instance.com
LIVEKIT_API_KEY=your-api-key
LIVEKIT_API_SECRET=your-api-secret

# OpenAI / LLM Configuration
OPENAI_API_KEY=your-openai-key
LLM_CHOICE=gpt-4o

# Deepgram Configuration
DEEPGRAM_API_KEY=your-deepgram-key

# ConnectWise Manage Configuration
CONNECTWISE_API_URL=https://your-company.connectwise.com/v4_6_release/apis/3.0
CONNECTWISE_COMPANY_ID=your-company
CONNECTWISE_PUBLIC_KEY=your-public-key
CONNECTWISE_PRIVATE_KEY=your-private-key
CONNECTWISE_AUTH_PREFIX=CompanyID+PublicKey

# Vodia PBX Configuration
VODIA_LDAP_HOST=ldap://your-vodia-pbx.com
VODIA_LDAP_PORT=389
VODIA_LDAP_BASE_DN=ou=users,dc=vodia,dc=com
VODIA_LDAP_BIND_DN=cn=admin,dc=vodia,dc=com
VODIA_LDAP_BIND_PASSWORD=your-ldap-password

# Department SIP Endpoints
SIP_SALES_ENDPOINT=sip:sales@your-vodia-pbx.com
SIP_SUPPORT_ENDPOINT=sip:support@your-vodia-pbx.com
SIP_ACCOUNTS_ENDPOINT=sip:accounts@your-vodia-pbx.com

# HTTP MCP Wrapper
MCP_WRAPPER_PORT=8089
MCP_WRAPPER_HOST=localhost
```

---

## Success Criteria

### Phase 1 Success
- Agent answers calls with TechPath greeting
- Agent correctly identifies caller needs (>80% accuracy)
- Agent suggests appropriate department
- Agent confirms choice with caller
- Cold transfers complete successfully to all departments
- Caller is disconnected after transfer

### Phase 2 Success
- HTTP MCP wrapper runs stable on port 8089
- Agent can discover ConnectWise tools
- Agent can lookup tickets by number
- Ticket information is correctly parsed
- Error handling works for invalid ticket numbers

### Phase 3 Success
- LDAP connectivity established
- Extension lookups work by full name
- Handles cases where user not found
- Returns correct extension numbers

### Phase 4 Success
- Warm transfer flow completes end-to-end
- Hold music plays during consultation
- Context properly passed to extension owner
- Extension owner can accept/reject transfer
- Fallback works if extension unavailable
- Caller informed of transfer status

### Phase 5 Success
- System runs stable for 24+ hours
- All errors logged appropriately
- Health checks pass consistently
- Documentation complete
- Deployed to production environment
