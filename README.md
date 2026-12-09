# VIKAS – daily AI reels for @vikas.aiworld

Two Hinglish reels a day, 6:00 AM and 7:00 PM IST, on AI tools, tips and news.

## Layout

- `make_reel.py` – renders a 9:16 reel (animated text + offline Hindi voice) from a script JSON
- `scripts/YYYY-MM-DD-am.json` / `-pm.json` – one script per reel (topic, caption, scenes)
- `videos/` – rendered MP4s; the public raw GitHub URL is what gets posted to Instagram
- `topics.md` – topics already used, so none repeat

## Setup

```bash
apt-get install -y espeak-ng fonts-noto-core libraqm0
pip install pillow
python3 make_reel.py scripts/2026-12-09-pm.json videos/2026-12-09-pm.mp4
```

## Script rules

- 7–8 scenes, 25–35 seconds total
- Scene 1 is a strong hook (`"style": "hook"`) – the first reel lost 73% of viewers in 3 seconds
- `text`: short Hinglish, first line big, extra lines in the accent colour
- `voice`: fully in Devanagari (English words spelled phonetically, e.g. चैटजीपीटी)
- Last scene `"style": "cta"` – save + follow
- Facts must be accurate and current; check anything news-like before using it

Video URL format: `https://raw.githubusercontent.com/dharamshn/VIKAS/main/videos/<file>.mp4`
