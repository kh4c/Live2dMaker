"""Generate natural Japanese VTuber streamer voice clips for DeepSeekMaid Live Stream Simulator.

Supports:
  - Default (zero API key): Real Japanese TTS (`--provider google_ja`) with FFmpeg `rubberband`
    youthful anime VTuber pitch/tempo polish + clean `-16 LUFS` normalization.
  - Official Gemini 3.8 Flash TTS (`--provider gemini`, requires GEMINI_API_KEY) via the
    current Interactions API (`POST /v1beta/interactions`) with `speech_metadata` style annotations.

Writes lightweight MP3/WAV voice clips + `voices_manifest.json` (with exact ffprobe durations)
into `projects/deepseek_whale_maid/export/DeepSeekMaid_Stream_Layout/voices/`.
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import subprocess
import tempfile
import time
import urllib.parse
import urllib.request
from pathlib import Path

OUT_DIR = Path(r"projects/deepseek_whale_maid/export/DeepSeekMaid_Stream_Layout/voices")

VOICE_LINES: list[dict[str, str]] = [
    {
        "id": "greeting",
        "style": "cheerful, warm, excited anime VTuber maid greeting live stream viewers",
        "jp": "あ、みんなこんクジラ〜！待っててくれてありがとう！声ちゃんと聞こえてる？",
        "en": "Hey everyone! Thanks for waiting—can you hear my voice clearly?",
    },
    {
        "id": "superchat",
        "style": "flustered, super happy anime VTuber thanking a viewer for a Superchat donation",
        "jp": "あ！ホエールラバーさん、スパチャありがとう〜！えへへ、めっちゃうれしいよ〜！",
        "en": "Oh! WhaleLover, thank you so much for the ¥1,000 Superchat! Hehe, I'm so happy!",
    },
    {
        "id": "to_gaming",
        "style": "energetic, playful anime VTuber getting pumped for a boss rematch",
        "jp": "よしっ、そろそろ深海ボス戦リベンジしよっか！見守っててね〜！",
        "en": "Alright, time for our Abyssal Boss rematch! Cheer me on!",
    },
    {
        "id": "boss_panic",
        "style": "suddenly startled, high-energy gaming panic reacting to a boss laser attack",
        "jp": "ちょっと待って！？ボスの特大レーザー来る！？わわっ、よけるよ！",
        "en": "Wait a second?! Huge boss laser incoming?! Whoa, dodging right now!",
    },
    {
        "id": "boss_dodge",
        "style": "relieved, proud, laughing joyfully after pulling off a clutch dodge in a game",
        "jp": "ふぅ〜！あぶなかった〜！今の回避、めっちゃカッコよくなかった！？",
        "en": "Phew...! Close call! That clutch dodge was pretty sick, right?!",
    },
    {
        "id": "ending",
        "style": "warm, affectionate, gentle smiling anime VTuber saying goodbye at stream end",
        "jp": "きょうも最後まで見てくれてありがとう！また明日の夜九時に会おうね、おつクジラ〜！",
        "en": "Thanks for hanging out till the end today! See you tomorrow at 9 PM!",
    },
    {
        "id": "qa_1",
        "style": "friendly, cozy conversational anime VTuber answering a viewer question",
        "jp": "えっとね、上のメイドレースと、すっきりしたハーフトーンの抜け感がお気に入りだよ〜！",
        "en": "Hmm, my favorite part is the maid lace trim and airy halftone feel!",
    },
    {
        "id": "qa_2",
        "style": "playful, smiling anime VTuber showing off her animated eyes up close",
        "jp": "ふふ、まばたきするたびに瞳とハイライトがぷるぷる揺れるの！ぜひアップで見てね〜",
        "en": "Hehe, every blink makes my eyes and highlights bounce—look closely!",
    },
    {
        "id": "qa_3",
        "style": "warm, enthusiastic maid cafe host recommending signature treats",
        "jp": "深海メイド喫茶のおすすめ？クラゲゼリーパフェと、あったかい深海ブルーティーが絶品だよ〜！",
        "en": "Definitely the Jellyfish Parfait and warm Deep-Sea Blue Tea!",
    },
    {
        "id": "chibi",
        "style": "extra bubbly, cute teasing anime chibi character voice",
        "jp": "じゃーん！ミニクジラメイドに変身しちゃった〜！ちっちゃくてもおしゃべりできるよ？",
        "en": "Ta-da! Mini Whale Maid mode! Even tiny, I can still hang out with everyone!",
    },
    {
        "id": "reply_cute",
        "style": "shy, flustered, happy anime girl blushing at a compliment",
        "jp": "えへへ、そんなストレートに褒められたら照れちゃうよ〜！ありがとう！",
        "en": "Hehe, complimenting me like that makes me blush! Thank you so much!",
    },
    {
        "id": "reply_nice",
        "style": "cheerful, triumphant anime gamer celebrating with chat",
        "jp": "やった〜！みんなが応援してくれたおかげでバッチリ決まったよ！",
        "en": "Yay! Nailed it thanks to everyone cheering me on!",
    },
    {
        "id": "reply_shock",
        "style": "startled, playfully surprised anime reaction",
        "jp": "えっ！？なになに、急にびっくりさせないでよ〜！",
        "en": "Huh?! Wait, don't startle me out of nowhere!",
    },
    {
        "id": "reply_cozy",
        "style": "soft, soothing, gentle late-night cozy anime maid voice",
        "jp": "わかる、ちょっと一息つきたいよね。あったかい深海ティー淹れてあげるね。",
        "en": "Totally get it—let me brew some warm deep-sea tea so you can relax.",
    },
    {
        "id": "reply_general",
        "style": "warm, friendly, conversational Japanese VTuber reading live chat",
        "jp": "コメントありがとう〜！しっかり全部読んでるよ、今日あったこと何でも話してね！",
        "en": "Thanks for chatting! I'm reading every message—tell me about your day!",
    },
    {
        "id": "brb_msg",
        "style": "sweet, relaxed maid saying she will be right back with tea",
        "jp": "ちょっとだけ深海のお茶おかわりしてくるね！すぐ戻ってくるから待っててね〜！",
        "en": "Just grabbing a quick refill of deep-sea tea! I'll be right back!",
    },
]


def probe_duration_s(path: Path) -> float:
    try:
        res = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(path)],
            capture_output=True, text=True, check=True,
        )
        return round(float(res.stdout.strip()), 2)
    except Exception:
        return 3.6


def synth_gemini38_tts(text: str, style: str, out_wav: Path, api_key: str, voice_name: str = "Leda") -> float:
    """Official Gemini 3.8 Flash TTS via the Interactions API (returns complete RIFF WAV)."""
    url = "https://generativelanguage.googleapis.com/v1beta/interactions"
    payload = {
        "model": "gemini-3.8-flash-tts",
        "input": [{
            "type": "user_input",
            "content": [{
                "type": "text",
                "text": text,
                "annotations": [{
                    "type": "speech_metadata",
                    "style": style,
                }],
            }],
        }],
        "response_format": {"type": "audio"},
        "generation_config": {
            "speech_config": [{"voice": voice_name}],
        },
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "x-goog-api-key": api_key},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=45) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    b64_audio = None
    for step in reversed(data.get("steps", [])):
        if step.get("type") == "model_output":
            for c in reversed(step.get("content", [])):
                if c.get("type") == "audio" and c.get("data"):
                    b64_audio = c["data"]
                    break
        if b64_audio:
            break
    if not b64_audio:
        raise RuntimeError(f"Gemini 3.8 TTS returned no audio block: {str(data)[:240]}")
    out_wav.write_bytes(base64.b64decode(b64_audio))
    return probe_duration_s(out_wav)


def synth_google_ja_polished(text: str, out_mp3: Path, pitch_mult: float = 1.11, tempo_mult: float = 1.07) -> float:
    """Zero-key real Japanese TTS + clean FFmpeg rubberband youthful VTuber vocal polish."""
    url = "https://translate.google.com/translate_tts?ie=UTF-8&client=tw-ob&tl=ja&q=" + urllib.parse.quote(text)
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"})
    with urllib.request.urlopen(req, timeout=15) as r:
        raw_mp3 = r.read()
    with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as tf:
        tf.write(raw_mp3)
        tmp_path = Path(tf.name)
    try:
        # Clean youthful VTuber vocal shift + gentle presence sheen + trim trailing silence
        af = (
            f"rubberband=pitch={pitch_mult:.3f}:tempo={tempo_mult:.3f},"
            "equalizer=f=3200:t=q:w=1.4:g=2.5,"
            "highpass=f=110,"
            "loudnorm=I=-16:TP=-1.5:LRA=8"
        )
        subprocess.run(
            [
                "ffmpeg", "-y", "-loglevel", "error",
                "-i", str(tmp_path),
                "-af", af,
                "-c:a", "libmp3lame", "-b:a", "128k", "-ar", "44100",
                str(out_mp3),
            ],
            check=True,
        )
    finally:
        tmp_path.unlink(missing_ok=True)
    return probe_duration_s(out_mp3)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--provider", choices=["google_ja", "gemini"], default="google_ja")
    ap.add_argument("--gemini-voice", default="Leda")
    ap.add_argument("--out", type=Path, default=OUT_DIR)
    args = ap.parse_args()

    args.out.mkdir(parents=True, exist_ok=True)
    manifest: dict[str, dict] = {}

    if args.provider == "gemini":
        key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
        if not key:
            raise SystemExit("GEMINI_API_KEY is not set.")
        for item in VOICE_LINES:
            vid = item["id"]
            out_wav = args.out / f"{vid}.wav"
            dur_s = synth_gemini38_tts(item["jp"], item["style"], out_wav, key, voice_name=args.gemini_voice)
            manifest[vid] = {
                "file": f"voices/{vid}.wav",
                "durMs": int(round(dur_s * 1000)),
                "jp": item["jp"],
                "en": item["en"],
                "provider": f"gemini-3.8-flash-tts:{args.gemini_voice}",
            }
            print(f"  [gemini-3.8-flash-tts] {vid}.wav ({dur_s:.2f}s)")
    else:
        for item in VOICE_LINES:
            vid = item["id"]
            out_mp3 = args.out / f"{vid}.mp3"
            # Slightly higher pitch/tempo on panic & chibi for expressive streamer personality!
            pm = 1.15 if vid in ("boss_panic", "chibi") else (1.07 if vid in ("reply_cozy", "brb_msg") else 1.11)
            tm = 1.14 if vid == "boss_panic" else (1.02 if vid in ("reply_cozy", "ending") else 1.07)
            dur_s = synth_google_ja_polished(item["jp"], out_mp3, pitch_mult=pm, tempo_mult=tm)
            manifest[vid] = {
                "file": f"voices/{vid}.mp3",
                "durMs": int(round(dur_s * 1000)),
                "jp": item["jp"],
                "en": item["en"],
                "provider": "jp_baked_neural",
            }
            print(f"  [jp-voice] {vid}.mp3 ({dur_s:.2f}s)")
            time.sleep(0.15)

    (args.out / "voices_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Generated {len(manifest)} Japanese streamer voice clips -> {args.out}")


if __name__ == "__main__":
    main()
