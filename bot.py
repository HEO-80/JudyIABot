#!/usr/bin/env python3

import os
import tempfile
import subprocess
import logging
from pathlib import Path
from dotenv import load_dotenv
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes
from google import genai
from google.genai import types
from faster_whisper import WhisperModel

load_dotenv(Path(__file__).parent / ".env")

TELEGRAM_TOKEN = os.environ["TELEGRAM_TOKEN"]
GEMINI_API_KEY = os.environ["GEMINI_API_KEY"]
ALLOWED_USER_ID = int(os.environ["ALLOWED_USER_ID"])
VOICE_MODEL = str(Path(__file__).parent / "voices/es_AR-daniela-high.onnx")

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
log = logging.getLogger(__name__)

client = genai.Client(api_key=GEMINI_API_KEY)
whisper = WhisperModel("small", device="cpu", compute_type="int8")

SYSTEM_PROMPT = (
    "Eres un asistente de voz. Responde siempre en español de forma clara y natural, "
    "como si estuvieras hablando en voz alta. "
    "NUNCA uses markdown: sin asteriscos, sin guiones de lista, sin almohadillas, sin negritas, "
    "sin cursivas, sin bloques de código. Solo texto plano y frases completas."
)

# Historial por usuario: lista de tipos Content
histories: dict[int, list] = {}


def get_history(user_id: int) -> list:
    return histories.setdefault(user_id, [])


def clean_for_tts(text: str) -> str:
    import re
    text = re.sub(r'\*+([^*]+)\*+', r'\1', text)   # **negrita** y *cursiva*
    text = re.sub(r'#+\s*', '', text)                # ## títulos
    text = re.sub(r'`+([^`]*)`+', r'\1', text)      # `código`
    text = re.sub(r'^\s*[-•]\s+', '', text, flags=re.MULTILINE)  # listas
    text = re.sub(r'\[([^\]]+)\]\([^\)]+\)', r'\1', text)        # [links](url)
    text = re.sub(r'\n{3,}', '\n\n', text)           # saltos excesivos
    return text.strip()


def transcribe(audio_path: str) -> str:
    segments, _ = whisper.transcribe(audio_path, language="es")
    return " ".join(s.text.strip() for s in segments).strip()


def text_to_speech(text: str, output_path: str) -> bool:
    try:
        proc = subprocess.run(
            ["piper-tts", "--model", VOICE_MODEL, "--output_file", output_path],
            input=text.encode(),
            capture_output=True,
            timeout=30,
        )
        return proc.returncode == 0
    except Exception as e:
        log.error("Piper error: %s", e)
        return False


def ogg_to_wav(ogg_path: str, wav_path: str) -> bool:
    proc = subprocess.run(
        ["ffmpeg", "-y", "-i", ogg_path, "-ar", "16000", "-ac", "1", wav_path],
        capture_output=True,
    )
    return proc.returncode == 0


async def ask_gemini(user_id: int, text: str) -> str:
    history = get_history(user_id)
    history.append(types.Content(role="user", parts=[types.Part(text=text)]))

    response = client.models.generate_content(
        model="gemini-2.5-flash-lite",
        contents=history,
        config=types.GenerateContentConfig(system_instruction=SYSTEM_PROMPT),
    )
    reply = response.text
    history.append(types.Content(role="model", parts=[types.Part(text=reply)]))
    return reply


async def send_voice_reply(update: Update, text: str):
    spoken = clean_for_tts(text)
    with tempfile.TemporaryDirectory() as tmp:
        out_wav = os.path.join(tmp, "response.wav")
        if text_to_speech(spoken, out_wav):
            with open(out_wav, "rb") as audio:
                await update.message.reply_voice(audio, caption=spoken[:1024])
        else:
            await update.message.reply_text(spoken)


async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ALLOWED_USER_ID:
        return
    await update.message.reply_text(
        "Hola! Mándame un mensaje de voz o de texto y te respondo con voz. "
        "Usa /reset para empezar una conversación nueva."
    )


async def cmd_reset(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ALLOWED_USER_ID:
        return
    histories.pop(update.effective_user.id, None)
    await update.message.reply_text("Conversación reiniciada.")


async def handle_voice(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ALLOWED_USER_ID:
        return

    await context.bot.send_chat_action(update.effective_chat.id, "record_voice")

    with tempfile.TemporaryDirectory() as tmp:
        ogg = os.path.join(tmp, "voice.ogg")
        wav = os.path.join(tmp, "voice.wav")

        voice_file = await update.message.voice.get_file()
        await voice_file.download_to_drive(ogg)

        if not ogg_to_wav(ogg, wav):
            await update.message.reply_text("Error convirtiendo el audio.")
            return

        user_text = transcribe(wav)
        if not user_text:
            await update.message.reply_text("No entendí el audio, intenta de nuevo.")
            return

        log.info("Transcripción: %s", user_text)

    try:
        reply = await ask_gemini(update.effective_user.id, user_text)
    except Exception as e:
        log.error("Gemini error: %s", e)
        await update.message.reply_text(f"Error al contactar con Gemini: {e}")
        return

    log.info("Respuesta: %s", reply)
    await send_voice_reply(update, reply)


async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ALLOWED_USER_ID:
        return

    await context.bot.send_chat_action(update.effective_chat.id, "typing")

    try:
        reply = await ask_gemini(update.effective_user.id, update.message.text)
    except Exception as e:
        await update.message.reply_text(f"Error: {e}")
        return

    await send_voice_reply(update, reply)


def main():
    app = Application.builder().token(TELEGRAM_TOKEN).build()
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("reset", cmd_reset))
    app.add_handler(MessageHandler(filters.VOICE, handle_voice))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))
    log.info("Bot iniciado. Esperando mensajes...")
    app.run_polling()


if __name__ == "__main__":
    main()
