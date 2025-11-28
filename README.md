# LiveKit Voice Agent

A LiveKit-powered voice AI agent framework that demonstrates how to build realtime conversational AI with MCP (Model Context Protocol) server integration.

## Features

- 🎤 Natural voice conversations with low latency
- 🔄 Real-time voice interaction with interruption handling
- 🛠️ Tool integration via MCP servers
- 🎯 Multiple provider options (OpenAI, Deepgram, Cartesia, etc.)
- 🔌 Extensible architecture for custom tools and agents

## Prerequisites

- Python 3.9 or later
- API Keys:
  - OpenAI API key
  - Deepgram API key
  - LiveKit credentials (optional - only if deploying to LiveKit Cloud)

## Quick Start

### 1. Install Dependencies

```bash
# Install dependencies using UV
uv sync
```

### 2. Download Required Model Files

Before first run, download the required model files (Silero VAD, turn detector):

```bash

# Download model files for MCP agent
uv run python entrypoint.py download-files
```

### 4. Run the Agent

```bash
# Basic agent (minimal configuration)
uv run python entrypoint.py console

# MCP agent (with MCP server integration)
uv run python entrypoint.py console

# Development mode (connects to LiveKit - optional)
uv run python entrypoint.py dev

# Production mode
uv run python entrypoint.py start
```

## Architecture

```
┌─────────────┐     ┌──────────────┐     ┌─────────────┐
│   LiveKit   │──b─▶│ Voice Agent  │───▶│ MCP Servers │
│   Client    │     │              │     │   (Tools)   │
└─────────────┘     └──────────────┘     └─────────────┘
                           │
                    ┌──────┴──────┐
                    │             │
              ┌─────▼────┐  ┌────▼─────┐
              │ Deepgram │  │  OpenAI  │
              │   STT    │  │ LLM/TTS  │
              └──────────┘  └──────────┘
```