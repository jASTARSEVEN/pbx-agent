  Quick Test (Console Mode - No LiveKit Server Required)

  cd pbx-agent
  uv run python entrypoint.py console

  This starts an interactive console where you can test the agent using your microphone/speakers locally.

  Development Mode (Connects to LiveKit)

  cd pbx-agent
  uv run python entrypoint.py dev

  This connects to your LiveKit server for testing with actual calls.

  Production Mode

  cd pbx-agent
  uv run python entrypoint.py start

  This runs the agent in production mode.

  First Time Setup

  If this is your first time running after cleanup, you may need to download required model files:

  cd pbx-agent
  uv run python entrypoint.py download-files

  Troubleshooting

  If you get any errors:
  1. Check .env file - Make sure all required API keys are set (OPENAI_API_KEY, DEEPGRAM_API_KEY, etc.)
  2. Install dependencies - Run uv sync in the pbx-agent folder
  3. Check logs - Any errors will be displayed in the console