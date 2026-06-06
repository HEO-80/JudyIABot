# JudyIA Bot

Telegram voice assistant that listens, thinks, and replies with voice.

- **Transcription:** faster-whisper (local, no API)
- **AI:** Gemini 2.5 Flash Lite
- **TTS:** piper-tts with Spanish voices

Accepts voice notes and text messages. Always replies with a voice note.

## Requirements

- Python 3.11+
- `piper-tts` installed system-wide (`pacman -S piper-tts` on Arch)
- `ffmpeg` installed system-wide

## Setup

```bash
git clone https://github.com/<you>/JudyIABot
cd JudyIABot
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

Download a piper voice model and place it in `voices/`:

```bash
mkdir voices
# Example: Spanish AR voice
wget -P voices/ https://huggingface.co/rhasspy/piper-voices/resolve/main/es/es_AR/daniela/high/es_AR-daniela-high.onnx
wget -P voices/ https://huggingface.co/rhasspy/piper-voices/resolve/main/es/es_AR/daniela/high/es_AR-daniela-high.onnx.json
```

Copy `.env.example` to `.env` and fill in your keys:

```bash
cp .env.example .env
```

## Configuration

```
TELEGRAM_TOKEN=your_bot_token
GEMINI_API_KEY=your_gemini_key
ALLOWED_USER_ID=your_telegram_user_id
```

## Run

```bash
python bot.py
```

Or as a systemd user service (see `telegram-voice-bot.service`).

## Commands

- `/start` — greeting
- `/reset` — clear conversation history
