import os
import tempfile
import subprocess
import zipfile
from pathlib import Path
from telegram import Update
from telegram.ext import Updater, MessageHandler, Filters, CallbackContext
import imageio_ffmpeg as ffmpeg_bin
import requests

BOT_TOKEN = "8226064165:AAFHJCyZosFSJaJJJRZH4Z6Yp1Nh_SSHDMc"
API_KEY = os.environ.get("API_KEY")
API_ENDPOINT = os.environ.get("API_ENDPOINT")

VARIANTS = [
    (0.002, 1.002, 1.002, 1.001),
    (0.003, 1.003, 1.001, 0.999),
    (-0.001, 1.001, 0.999, 1.002),
    (0.0005, 0.998, 1.003, 0.998),
    (-0.002, 1.0005, 1.000, 1.003),
]

def run_ffmpeg(cmd):
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return proc.returncode, proc.stdout, proc.stderr

def process_video(input_path, output_dir):
    ffmpeg_exe = ffmpeg_bin.get_ffmpeg_exe()
    outputs = []
    for i, (brightness, contrast, saturation, speed) in enumerate(VARIANTS, start=1):
        out_path = os.path.join(output_dir, f"variant_{i}.mp4")
        vf_filter = f"eq=brightness={brightness}:contrast={contrast}:saturation={saturation},setpts=PTS/{speed}"
        cmd = [
            ffmpeg_exe, "-y", "-i", input_path,
            "-vf", vf_filter,
            "-filter:a", f"atempo={speed}",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
            "-c:a", "aac", "-b:a", "128k",
            out_path
        ]
        code, out, err = run_ffmpeg(cmd)
        if code != 0:
            err_file = os.path.join(output_dir, f"ffmpeg_error_variant_{i}.log")
            with open(err_file, "wb") as ef:
                ef.write(err)
            raise RuntimeError(f"ffmpeg failed for variant {i} (see {err_file})")
        outputs.append(out_path)
    return outputs

def zip_files(files, zip_path):
    with zipfile.ZipFile(zip_path, 'w') as zf:
        for f in files:
            zf.write(f, Path(f).name)

def send_zip_to_api(zip_path):
    if not API_KEY or not API_ENDPOINT:
        return None
    headers = {"Authorization": f"Bearer {API_KEY}"}
    files = {"file": (Path(zip_path).name, open(zip_path, "rb"), "application/zip")}
    try:
        resp = requests.post(API_ENDPOINT, headers=headers, files=files, timeout=120)
        resp.raise_for_status()
        try:
            return resp.json()
        except Exception:
            return resp.text
    finally:
        files["file"][1].close()

def handle_video(update: Update, context: CallbackContext):
    msg = update.message
    if not msg or not msg.video:
        msg.reply_text("Merci d'envoyer une vidéo mp4.")
        return
    with tempfile.TemporaryDirectory() as tmpdir:
        vl = msg.video.get_file()
        input_path = os.path.join(tmpdir, "input.mp4")
        vl.download(input_path)
        msg.reply_text("Traitement ultra discret en cours... ⏳")
        try:
            variants = process_video(input_path, tmpdir)
        except Exception as e:
            msg.reply_text(f"Erreur pendant le traitement : {e}")
            return
        zip_path = os.path.join(tmpdir, "variants.zip")
        zip_files(variants, zip_path)
        api_result = None
        try:
            api_result = send_zip_to_api(zip_path)
        except Exception as e:
            api_result = f"Upload API failed: {e}"
        with open(zip_path, "rb") as f:
            msg.reply_document(document=f, filename="variants.zip")
        final = "✅ Fini ! Voici tes 5 variantes en zip."
        if api_result is not None:
            final += f"\nRésultat upload API : {api_result}"
        msg.reply_text(final)

def main():
    if not BOT_TOKEN or BOT_TOKEN.strip() == "":
        raise ValueError("BOT_TOKEN manquant.")
    updater = Updater(BOT_TOKEN, use_context=True)
    dp = updater.dispatcher
    dp.add_handler(MessageHandler(Filters.video, handle_video))
    updater.start_polling()
    updater.idle()

if __name__ == "__main__":
    main()
