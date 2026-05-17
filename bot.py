import os
import tempfile
import glob
import shutil
import logging
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, filters, ContextTypes
import google.generativeai as genai
from dotenv import load_dotenv
import yt_dlp

logger = logging.getLogger(__name__)

load_dotenv()

TOKEN = os.getenv("TELEGRAM_TOKEN")
API_KEY = os.getenv("GEMINI_API_KEY")

# Configure the generative model
genai.configure(api_key=API_KEY)
model = genai.GenerativeModel('gemini-2.5-flash')

def generate_content(full_prompt: str) -> str:
    try:
        response = model.generate_content(full_prompt)
        return response.text if hasattr(response, 'text') else "Sorry, I couldn't generate a response."
    except Exception as e:
        return f"There was an error generating the response: {str(e)}"

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user_id = update.effective_user.first_name
    system_message = f"Hello {user_id}! I am a chatbot. How can I help you today?"
    await update.message.reply_text(system_message)

async def chat(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user_message = update.message.text
    response_text = generate_content(user_message)
    await update.message.reply_text(response_text)

async def music(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not context.args:
        await update.message.reply_text("Please provide a song name.\nUsage: /music <song name>\nExample: /music Shape of You")
        return

    query = " ".join(context.args)
    status_message = await update.message.reply_text(f"Searching and downloading '{query}'... Please wait.")

    temp_dir = tempfile.mkdtemp()

    try:
        # Download audio (mp3)
        ydl_opts_audio = {
            'format': 'bestaudio/best',
            'postprocessors': [{
                'key': 'FFmpegExtractAudio',
                'preferredcodec': 'mp3',
                'preferredquality': '192',
            }],
            'outtmpl': os.path.join(temp_dir, 'audio.%(ext)s'),
            'noplaylist': True,
            'default_search': 'ytsearch',
            'quiet': True,
            'no_warnings': True,
        }

        title = query
        video_url = None
        with yt_dlp.YoutubeDL(ydl_opts_audio) as ydl:
            info = ydl.extract_info(f"ytsearch1:{query}", download=True)
            if info and 'entries' in info and info['entries']:
                entry = info['entries'][0]
                title = entry.get('title', query)
                video_url = entry.get('webpage_url') or entry.get('url')
            elif info and 'title' in info:
                title = info.get('title', query)
                video_url = info.get('webpage_url') or info.get('url')

        # Find the downloaded audio file
        audio_files = glob.glob(os.path.join(temp_dir, 'audio.*'))
        audio_path = None
        for f in audio_files:
            if f.endswith('.mp3'):
                audio_path = f
                break
        if not audio_path and audio_files:
            audio_path = audio_files[0]

        # Download video (mp4) using the URL from the first search
        ydl_opts_video = {
            'format': 'best',
            'max_filesize': 50 * 1024 * 1024,
            'outtmpl': os.path.join(temp_dir, 'video.%(ext)s'),
            'noplaylist': True,
            'merge_output_format': 'mp4',
            'quiet': True,
            'no_warnings': True,
        }

        download_target = video_url if video_url else f"ytsearch1:{query}"
        with yt_dlp.YoutubeDL(ydl_opts_video) as ydl:
            ydl.extract_info(download_target, download=True)

        # Find the downloaded video file
        video_files = glob.glob(os.path.join(temp_dir, 'video.*'))
        video_path = None
        for f in video_files:
            if f.endswith('.mp4'):
                video_path = f
                break
        if not video_path and video_files:
            video_path = video_files[0]

        # Send audio file
        if audio_path and os.path.exists(audio_path):
            file_size = os.path.getsize(audio_path)
            if file_size > 50 * 1024 * 1024:
                await update.message.reply_text("Audio file is too large for Telegram (>50MB).")
            else:
                with open(audio_path, 'rb') as audio_file:
                    await update.message.reply_audio(audio=audio_file, title=title)
        else:
            await update.message.reply_text("Could not download audio. Please try another song.")

        # Send video file
        if video_path and os.path.exists(video_path):
            file_size = os.path.getsize(video_path)
            if file_size > 50 * 1024 * 1024:
                await update.message.reply_text("Video file is too large for Telegram (>50MB).")
            else:
                with open(video_path, 'rb') as video_file:
                    await update.message.reply_video(video=video_file, caption=title)
        else:
            await update.message.reply_text("Could not download video. Please try another song.")

    except Exception as e:
        logging.exception("Error in /music command for query '%s'", query)
        await update.message.reply_text("An error occurred while processing your request.\nPlease try again with a different song.")

    finally:
        # Clean up temp directory
        shutil.rmtree(temp_dir, ignore_errors=True)
        # Always delete the status message
        try:
            await status_message.delete()
        except Exception:
            pass

# Build the application
app = ApplicationBuilder().token(TOKEN).build()

# Add handlers
app.add_handler(CommandHandler("start", start))
app.add_handler(CommandHandler("music", music))
app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, chat))

# Run the bot
app.run_polling()
