#!/usr/bin/env python3
"""Render a 9:16 Instagram reel from a script JSON.

Usage: python3 make_reel.py scripts/2026-12-09-pm.json videos/2026-12-09-pm.mp4

Script JSON:
{
  "topic": "...",
  "caption": "...",
  "scenes": [
    {"text": "Line 1\nLine 2", "voice": "Devanagari text for the voice", "style": "hook|normal|cta"}
  ]
}
The first line of each scene's text is shown large in white, the other lines in the accent colour.
"""
import json, math, os, subprocess, sys, tempfile, wave

from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H, FPS = 1080, 1920, 30
HANDLE = "@vikas.aiworld"
FONT_BOLD = "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf"
FONT_REG = "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf"
WHITE = (255, 255, 255)
ACCENT = (0, 229, 255)
HOOK = (255, 214, 0)
MUTED = (160, 175, 200)
PAD = 0.25  # silence after each scene's voice, seconds


LATIN = {FONT_BOLD: "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
         FONT_REG: "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf"}
_cache = {}


class MixedFont:
    """Devanagari font plus a Latin font; text is split into script runs."""

    def __init__(self, path, size):
        self.dev = ImageFont.truetype(path, size, layout_engine=ImageFont.Layout.RAQM)
        self.lat = ImageFont.truetype(LATIN[path], size, layout_engine=ImageFont.Layout.RAQM)
        self.size = size

    def runs(self, text):
        out = []
        for ch in text:
            dev = "ऀ" <= ch <= "ॿ" or ch in "‌‍"
            neutral = ch in " "
            kind = out[-1][0] if (neutral and out) else ("d" if dev else "l")
            if out and out[-1][0] == kind:
                out[-1][1] += ch
            else:
                out.append([kind, ch])
        return [(self.dev if k == "d" else self.lat, s) for k, s in out]

    def length(self, text):
        return sum(f.getlength(s) for f, s in self.runs(text))

    def height(self):
        return int(self.size * 1.25)

    def draw(self, draw, xy, text, fill):
        x, y = xy
        base = y + self.dev.getmetrics()[0] * 0.85
        for f, s in self.runs(text):
            draw.text((x, base), s, font=f, fill=fill, anchor="ls")
            x += f.getlength(s)


def font(path, size):
    key = (path, size)
    if key not in _cache:
        _cache[key] = MixedFont(path, size)
    return _cache[key]


def tts(text, out):
    subprocess.run(["espeak-ng", "-v", "hi", "-s", "168", "-p", "48", "-a", "180",
                    "-w", out, text], check=True)
    with wave.open(out) as w:
        return w.getnframes() / w.getframerate(), w.getframerate()


def build_audio(scenes, tmp):
    durs, parts = [], []
    for i, s in enumerate(scenes):
        p = os.path.join(tmp, f"v{i}.wav")
        d, _ = tts(s["voice"], p)
        durs.append(d + PAD)
        parts.append(p)
    # concatenate with padding using ffmpeg
    lst = os.path.join(tmp, "list.txt")
    with open(lst, "w") as f:
        for p, d in zip(parts, durs):
            f.write(f"file '{p}'\n")
    filt = "".join(f"[{i}:a]apad=pad_dur={PAD}[a{i}];" for i in range(len(parts)))
    filt += "".join(f"[a{i}]" for i in range(len(parts))) + f"concat=n={len(parts)}:v=0:a=1[out]"
    out = os.path.join(tmp, "voice.wav")
    cmd = ["ffmpeg", "-y", "-loglevel", "error"]
    for p in parts:
        cmd += ["-i", p]
    cmd += ["-filter_complex", filt, "-map", "[out]", "-ar", "44100", "-ac", "2", out]
    subprocess.run(cmd, check=True)
    return durs, out


def make_background():
    bg = Image.new("RGB", (W, H + 600), (8, 10, 28))
    d = ImageDraw.Draw(bg)
    for y in range(bg.height):  # vertical gradient
        t = y / bg.height
        d.line([(0, y), (W, y)], fill=(int(8 + 20 * t), int(10 + 6 * t), int(28 + 40 * t)))
    glow = Image.new("RGB", bg.size, (0, 0, 0))
    g = ImageDraw.Draw(glow)
    for cx, cy, r, c in [(180, 400, 420, (0, 120, 255)), (950, 1300, 480, (140, 0, 255)),
                         (300, 2100, 400, (0, 200, 220))]:
        g.ellipse([cx - r, cy - r, cx + r, cy + r], fill=c)
    glow = glow.filter(ImageFilter.GaussianBlur(220))
    return Image.blend(bg, Image.eval(glow, lambda v: v), 0.35)


def wrap(draw, text, f, maxw):
    lines = []
    for para in text.split("\n"):
        words, cur = para.split(" "), ""
        for w in words:
            trial = (cur + " " + w).strip()
            if f.length(trial) <= maxw or not cur:
                cur = trial
            else:
                lines.append(cur)
                cur = w
        lines.append(cur)
    return lines


def ease(t):
    return 1 - (1 - min(max(t, 0), 1)) ** 3


def draw_scene(img, scene, t, idx, total):
    d = ImageDraw.Draw(img)
    style = scene.get("style", "normal")
    first, *rest = scene["text"].split("\n")
    a = ease(t / 0.35)
    shift = int((1 - a) * 80)

    big = font(FONT_BOLD, 104 if style == "hook" else 92)
    small = font(FONT_BOLD, 70)
    blocks = [(l, big, HOOK if style == "hook" else WHITE) for l in wrap(d, first, big, W - 170)]
    for r in rest:
        blocks += [(l, small, ACCENT) for l in wrap(d, r, small, W - 180)]
    heights = [f.height() + 18 for _, f, _ in blocks]
    y = (H - sum(heights)) // 2 - 40 + shift

    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    # card behind text
    ld.rounded_rectangle([50, y - 70, W - 50, y + sum(heights) + 50], radius=48,
                         fill=(255, 255, 255, int(18 * a)), outline=(*ACCENT, int(90 * a)), width=3)
    for (l, f, c), h in zip(blocks, heights):
        x = (W - f.length(l)) / 2
        f.draw(ld, (x + 4, y + 4), l, (0, 0, 0, int(150 * a)))
        f.draw(ld, (x, y), l, (*c, int(255 * a)))
        y += h
    img.paste(layer, (0, 0), layer)

    # top pill
    pill = font(FONT_BOLD, 40)
    label = "AI TIP" if style != "cta" else "FOLLOW"
    pw = pill.length(label) + 70
    d.rounded_rectangle([(W - pw) / 2, 150, (W + pw) / 2, 225], radius=38, fill=ACCENT)
    pill.draw(d, ((W - pw) / 2 + 35, 170), label, (8, 10, 28))


def render(script_path, out_path):
    script = json.load(open(script_path, encoding="utf-8"))
    scenes = script["scenes"]
    with tempfile.TemporaryDirectory() as tmp:
        durs, voice = build_audio(scenes, tmp)
        total = sum(durs)
        bg = make_background()
        hfont = font(FONT_REG, 44)
        ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                               "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", voice,
                               "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p",
                               "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", out_path],
                              stdin=subprocess.PIPE)
        n = int(total * FPS)
        starts = [sum(durs[:i]) for i in range(len(durs))]
        for fr in range(n):
            t = fr / FPS
            idx = max(i for i, s in enumerate(starts) if s <= t)
            off = int(300 * (t / total))
            img = bg.crop((0, off, W, off + H))
            draw_scene(img, scenes[idx], t - starts[idx], idx, len(scenes))
            d = ImageDraw.Draw(img)
            hfont.draw(d, ((W - hfont.length(HANDLE)) / 2, H - 260), HANDLE, MUTED)
            d.rounded_rectangle([80, H - 170, W - 80, H - 158], radius=6, fill=(60, 70, 95))
            d.rounded_rectangle([80, H - 170, 80 + int((W - 160) * t / total), H - 158], radius=6, fill=ACCENT)
            ff.stdin.write(img.tobytes())
        ff.stdin.close()
        ff.wait()
    print(f"{out_path}: {total:.1f}s")


if __name__ == "__main__":
    render(sys.argv[1], sys.argv[2])
