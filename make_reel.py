#!/usr/bin/env python3
"""Render a 9:16 Instagram reel from a script JSON (v2: kinetic text, icons, particles).

Usage:
  python3 make_reel.py SCRIPT.json OUT.mp4                     # silent preview (timing estimated)
  python3 make_reel.py SCRIPT.json OUT.mp4 --audio voice.mp3   # use your own voiceover
  python3 make_reel.py SCRIPT.json OUT.mp4 --tts [VOICE]       # offline Kokoro Hindi voice (see README)

Script JSON:
{
  "topic": "...", "badge": "AI 2026 • Part 1/5", "caption": "...",
  "scenes": [
    {"icon": "🤖", "text": "Main line with *highlight*\nSub line", "voice": "Devanagari voice text",
     "style": "hook|normal|cta", "dur": 3.5}
  ]
}
- First line of text: big, words pop in one by one. Other lines: accent colour, fade in after.
- Words in *asterisks* get a yellow highlight box.
- dur is optional; otherwise duration is estimated from the voice text. With --audio, scene
  durations are scaled so the video matches the voiceover length.
"""
import argparse, json, math, os, random, subprocess, tempfile, wave

from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H, FPS = 1080, 1920, 30
HANDLE = "@vikas.aiworld"
NOTO = "/usr/share/fonts/truetype/noto/"
DEV_B, DEV_R = NOTO + "NotoSansDevanagari-Bold.ttf", NOTO + "NotoSansDevanagari-Regular.ttf"
LAT = {DEV_B: NOTO + "NotoSans-Bold.ttf", DEV_R: NOTO + "NotoSans-Regular.ttf"}
EMOJI = NOTO + "NotoColorEmoji.ttf"
WHITE, ACCENT, HOOK, MUTED, DARK = (255, 255, 255), (0, 229, 255), (255, 214, 0), (165, 178, 205), (8, 10, 28)
_cache = {}


class MixedFont:
    """Devanagari + Latin font pair; text is split into script runs and baseline-aligned."""

    def __init__(self, path, size):
        self.dev = ImageFont.truetype(path, size, layout_engine=ImageFont.Layout.RAQM)
        self.lat = ImageFont.truetype(LAT[path], size, layout_engine=ImageFont.Layout.RAQM)
        self.size = size

    def runs(self, text):
        out = []
        for ch in text:
            dev = "ऀ" <= ch <= "ॿ" or ch in "‌‍"
            kind = out[-1][0] if (ch == " " and out) else ("d" if dev else "l")
            if out and out[-1][0] == kind:
                out[-1][1] += ch
            else:
                out.append([kind, ch])
        return [(self.dev if k == "d" else self.lat, s) for k, s in out]

    def length(self, text):
        return sum(f.getlength(s) for f, s in self.runs(text))

    def height(self):
        return int(self.size * 1.3)

    def draw(self, draw, xy, text, fill):
        x, y = xy
        base = y + self.dev.getmetrics()[0] * 0.85
        for f, s in self.runs(text):
            draw.text((x, base), s, font=f, fill=fill, anchor="ls")
            x += f.getlength(s)


def font(path, size):
    if (path, size) not in _cache:
        _cache[(path, size)] = MixedFont(path, size)
    return _cache[(path, size)]


def emoji_img(ch, size):
    key = ("emoji", ch, size)
    if key not in _cache:
        f = ImageFont.truetype(EMOJI, 109)
        im = Image.new("RGBA", (150, 150), (0, 0, 0, 0))
        ImageDraw.Draw(im).text((10, 10), ch, font=f, embedded_color=True)
        im = im.crop(im.getbbox() or (0, 0, 1, 1))
        _cache[key] = im.resize((max(2, size), max(2, int(size * im.height / im.width))), Image.LANCZOS)
    return _cache[key]


def ease_out(t):
    t = min(max(t, 0), 1)
    return 1 - (1 - t) ** 3


def back_out(t):  # overshoot pop
    t = min(max(t, 0), 1)
    c = 1.9
    return 1 + (c + 1) * (t - 1) ** 3 + c * (t - 1) ** 2


# ---------- audio ----------
KOKORO_DIR = os.environ.get("KOKORO_DIR", os.path.expanduser("~/kokoro"))
_kokoro = None


def kokoro_say(text, out, voice="hm_omega", speed=1.08):
    """Natural offline Hindi voice (Kokoro-82M, voices hm_omega/hm_psi male, hf_alpha/hf_beta female)."""
    global _kokoro
    import soundfile as sf
    from kokoro_onnx import Kokoro
    if _kokoro is None:
        _kokoro = Kokoro(os.path.join(KOKORO_DIR, "kokoro-v1.0.int8.onnx"), os.path.join(KOKORO_DIR, "voices-v1.0.bin"))
    samples, sr = _kokoro.create(text, voice=voice, speed=speed, lang="hi")
    sf.write(out, samples, sr)


def tts_scenes(scenes, tmp, voice="hm_omega"):
    durs, parts = [], []
    for i, s in enumerate(scenes):
        p = os.path.join(tmp, f"v{i}.wav")
        if voice == "espeak":
            subprocess.run(["espeak-ng", "-v", "hi", "-s", "168", "-p", "48", "-a", "180", "-w", p, s["voice"]],
                           check=True)
        else:
            kokoro_say(s["voice"], p, voice)
        with wave.open(p) as w:
            durs.append(w.getnframes() / w.getframerate() + 0.25)
        parts.append(p)
    filt = "".join(f"[{i}:a]apad=pad_dur=0.25[a{i}];" for i in range(len(parts)))
    filt += "".join(f"[a{i}]" for i in range(len(parts))) + f"concat=n={len(parts)}:v=0:a=1[out]"
    out = os.path.join(tmp, "voice.wav")
    cmd = ["ffmpeg", "-y", "-loglevel", "error"]
    for p in parts:
        cmd += ["-i", p]
    subprocess.run(cmd + ["-filter_complex", filt, "-map", "[out]", "-ar", "44100", "-ac", "2", out], check=True)
    return durs, out


def audio_len(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                       capture_output=True, text=True, check=True)
    return float(r.stdout.strip())


def estimate(s):
    if "dur" in s:
        return float(s["dur"])
    words = len(s.get("voice", s["text"]).split())
    return max(2.2, words / 2.7 + 0.5)


# ---------- visuals ----------
def make_background():
    bg = Image.new("RGB", (W, H), DARK)
    d = ImageDraw.Draw(bg)
    for y in range(H):
        t = y / H
        d.line([(0, y), (W, y)], fill=(int(8 + 18 * t), int(10 + 4 * t), int(30 + 36 * t)))
    for x in range(0, W, 90):  # subtle grid
        d.line([(x, 0), (x, H)], fill=(22, 28, 60))
    for y in range(0, H, 90):
        d.line([(0, y), (W, y)], fill=(22, 28, 60))
    return bg


def make_glow():
    g = Image.new("RGB", (W * 2, H * 2), (0, 0, 0))
    gd = ImageDraw.Draw(g)
    for cx, cy, r, c in [(500, 700, 520, (0, 110, 255)), (1700, 2000, 600, (150, 0, 255)),
                         (700, 3200, 520, (0, 200, 220)), (1600, 600, 380, (255, 0, 140))]:
        gd.ellipse([cx - r, cy - r, cx + r, cy + r], fill=c)
    return g.filter(ImageFilter.GaussianBlur(260))


random.seed(7)
PARTICLES = [(random.uniform(0, W), random.uniform(0, H), random.uniform(1.5, 4.5), random.uniform(10, 45),
              random.uniform(0, 6.28)) for _ in range(70)]


def frame_bg(bg, glow, t):
    ox = int(W / 2 + math.sin(t * 0.35) * 260)
    oy = int(H / 2 + math.cos(t * 0.27) * 380)
    img = Image.blend(bg, glow.crop((ox, oy, ox + W, oy + H)), 0.38)
    d = ImageDraw.Draw(img)
    for x, y, r, sp, ph in PARTICLES:
        yy = (y - t * sp) % H
        xx = x + math.sin(t + ph) * 12
        a = int(120 + 100 * math.sin(t * 2 + ph))
        d.ellipse([xx - r, yy - r, xx + r, yy + r], fill=(a // 2, a, 255))
    return img


def wrap(text, f, maxw):
    lines, cur = [], ""
    for w in text.split(" "):
        trial = (cur + " " + w).strip()
        if f.length(trial.replace("*", "")) <= maxw or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    return lines + [cur]


def draw_scene(img, scene, t, dur):
    style = scene.get("style", "normal")
    first, *rest = scene["text"].split("\n")
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)

    out_a = 1 - ease_out((t - (dur - 0.12)) / 0.12)  # quick fade at the end
    big = font(DEV_B, 108 if style == "hook" else 96)
    small = font(DEV_B, 68)
    main_lines = wrap(first, big, W - 160)
    sub_lines = [l for r in rest for l in wrap(r, small, W - 180)]

    icon = scene.get("icon")
    icon_h = 320 if icon else 0
    total_h = icon_h + len(main_lines) * big.height() + (30 if sub_lines else 0) + len(sub_lines) * small.height()
    y = (H - total_h) // 2 - 30

    shake = (math.sin(t * 60) * 10 * max(0, 1 - t / 0.45)) if style == "hook" else 0

    if icon:
        p = back_out(t / 0.35)
        size = max(2, int(200 * p) // 4 * 4)
        em = emoji_img(icon, size)
        bob = math.sin(t * 3) * 10
        # glow ring
        ring = int(135 * p)
        cx, cy = W // 2, y + 140
        ld.ellipse([cx - ring, cy - ring + bob, cx + ring, cy + ring + bob], fill=(0, 229, 255, int(40 * out_a)),
                   outline=(0, 229, 255, int(140 * out_a)), width=4)
        em2 = em.copy()
        em2.putalpha(em2.getchannel("A").point(lambda v: int(v * out_a)))
        layer.alpha_composite(em2, (cx - em.width // 2, int(cy - em.height // 2 + bob)))
        y += icon_h

    # main line: words pop in one by one
    color = HOOK if style == "hook" else WHITE
    wi = 0
    for line in main_lines:
        words = line.split(" ")
        widths = [big.length(w.replace("*", "")) for w in words]
        space = big.length(" ")
        x = (W - (sum(widths) + space * (len(words) - 1))) / 2 + shake
        for w, ww in zip(words, widths):
            p = (t - 0.05 - wi * 0.09) / 0.3
            a = ease_out(p) * out_a
            if a > 0:
                lift = (1 - back_out(p)) * 50
                hl = w.startswith("*") and w.rstrip(".,!?").endswith("*")
                clean = w.replace("*", "")
                if hl:
                    pad = 14
                    grow = ease_out((t - 0.3 - wi * 0.09) / 0.3)
                    top = y + big.size * 0.10 + lift
                    ld.rounded_rectangle([x - pad, top, x - pad + (ww + pad * 2) * grow,
                                          top + big.size * 1.05], radius=16,
                                         fill=(255, 214, 0, int(255 * a)))
                big.draw(ld, (x + 5, y + 5 + lift), clean, (0, 0, 0, int(160 * a)))
                big.draw(ld, (x, y + lift), clean, ((*DARK, int(255 * a)) if hl else (*color, int(255 * a))))
            x += ww + space
            wi += 1
        y += big.height()

    if sub_lines:
        y += 30
        start = 0.25 + wi * 0.09
        a = ease_out((t - start) / 0.35) * out_a
        slide = (1 - ease_out((t - start) / 0.35)) * 40
        for line in sub_lines:
            x = (W - small.length(line)) / 2
            small.draw(ld, (x + 4, y + 4 + slide), line, (0, 0, 0, int(150 * a)))
            small.draw(ld, (x, y + slide), line, (*ACCENT, int(255 * a)))
            y += small.height()

    img.paste(layer, (0, 0), layer)


def draw_chrome(img, script, t, total, scene_i, n):
    d = ImageDraw.Draw(img)
    pill = font(DEV_B, 40)
    label = script.get("badge", "AI TIP")
    pw = pill.length(label) + 70
    d.rounded_rectangle([(W - pw) / 2, 150, (W + pw) / 2, 228], radius=39, fill=ACCENT)
    pill.draw(d, ((W - pw) / 2 + 35, 170), label, DARK)
    hf = font(DEV_R, 44)
    hf.draw(d, ((W - hf.length(HANDLE)) / 2, H - 265), HANDLE, MUTED)
    # segmented progress bar, one segment per scene
    gap, x0, x1 = 10, 80, W - 80
    seg = (x1 - x0 - gap * (n - 1)) / n
    for i in range(n):
        sx = x0 + i * (seg + gap)
        d.rounded_rectangle([sx, H - 172, sx + seg, H - 160], radius=6, fill=(55, 64, 92))
        fill = 1 if i < scene_i else (0 if i > scene_i else None)
        if fill is None:
            fill = scene_frac
        if fill > 0:
            d.rounded_rectangle([sx, H - 172, sx + seg * fill, H - 160], radius=6, fill=ACCENT)


scene_frac = 0


def render(script_path, out_path, audio=None, tts=None):
    global scene_frac
    script = json.load(open(script_path, encoding="utf-8"))
    scenes = script["scenes"]
    with tempfile.TemporaryDirectory() as tmp:
        voice = None
        if tts:
            durs, voice = tts_scenes(scenes, tmp, tts)
        else:
            durs = [estimate(s) for s in scenes]
            if audio:
                voice = audio
                k = audio_len(audio) / sum(durs)
                durs = [d * k for d in durs]
        total = sum(durs)
        starts = [sum(durs[:i]) for i in range(len(durs))]
        bg, glow = make_background(), make_glow()
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
               "-r", str(FPS), "-i", "-"]
        if voice:
            cmd += ["-i", voice, "-c:a", "aac", "-b:a", "160k", "-shortest"]
        else:
            cmd += ["-f", "lavfi", "-t", f"{total:.2f}", "-i", "anullsrc=r=44100:cl=stereo", "-c:a", "aac", "-shortest"]
        cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
                "-movflags", "+faststart", out_path]
        ff = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        for fr in range(int(total * FPS)):
            t = fr / FPS
            i = max(k for k, s in enumerate(starts) if s <= t)
            lt = t - starts[i]
            scene_frac = lt / durs[i]
            img = frame_bg(bg, glow, t)
            draw_scene(img, scenes[i], lt, durs[i])
            draw_chrome(img, script, t, total, i, len(scenes))
            ff.stdin.write(img.tobytes())
        ff.stdin.close()
        ff.wait()
    print(f"{out_path}: {total:.1f}s")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("script")
    ap.add_argument("out")
    ap.add_argument("--audio")
    ap.add_argument("--tts", nargs="?", const="hm_omega", help="hm_omega (default), hm_psi, hf_alpha, hf_beta or espeak")
    a = ap.parse_args()
    render(a.script, a.out, a.audio, a.tts)
