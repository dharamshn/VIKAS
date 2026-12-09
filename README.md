# VIKAS – daily AI reels for @vikas.aiworld

Two Hinglish reels a day, 6:00 AM and 7:00 PM IST, on AI tools, tips and news.

## Layout

- `make_reel.py` – renders a 9:16 reel (animated text + offline Hindi voice) from a script JSON
- `scripts/YYYY-MM-DD-am.json` / `-pm.json` – one script per reel (topic, caption, scenes)
- `videos/` – rendered MP4s; the public raw GitHub URL is what gets posted to Instagram
- `topics.md` – topics already used, so none repeat

## Setup

```bash
apt-get install -y espeak-ng fonts-noto-core fonts-noto-color-emoji libraqm0
pip install --break-system-packages pillow kokoro-onnx soundfile
mkdir -p ~/kokoro && cd ~/kokoro
curl -LO https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.int8.onnx
curl -LO https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin
cd -
python3 make_reel.py scripts/series-1-ai-agents.json videos/series-1-ai-agents.mp4 --tts hm_omega
```

Voice: Kokoro natural Hindi voice `hm_omega` (male, default). Others: `hm_psi`, `hf_alpha`, `hf_beta` (female).
Own voiceover instead: `--audio voice.mp3` (scenes are stretched to fit it).

## AI 2026 series (one topic per reel, explained fully)

1. AI Agents ✅
2. AI Video Generation
3. AI Coding
4. Real-Time AI
5. AI Automation

## Script rules

- Series reels: 9–10 scenes, 45–60 seconds; daily tips: 7–8 scenes, 25–35 seconds
- Each scene can have an `icon` (one emoji); wrap one key word in `*asterisks*` to highlight it
- Use `›` instead of `→` (the font has no arrow glyph)
- Scene 1 is a strong hook (`"style": "hook"`) – the first reel lost 73% of viewers in 3 seconds
- `text`: short Hinglish, first line big, extra lines in the accent colour
- `voice`: fully in Devanagari (English words spelled phonetically, e.g. चैटजीपीटी)
- Last scene `"style": "cta"` – save + follow
- Facts must be accurate and current; check anything news-like before using it

Video URL format: `https://raw.githubusercontent.com/dharamshn/VIKAS/main/videos/<file>.mp4`
