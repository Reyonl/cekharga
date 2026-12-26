#!/usr/bin/env python3
"""Render 9:16 vertical videos (MP4) from generated script JSONs using ffmpeg."""
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = ROOT / "output" / "scripts"
OUT_VIDEOS = ROOT / "output" / "videos"
OUT_VIDEOS.mkdir(parents=True, exist_ok=True)

FONT = "assets/fonts/arialbd.ttf"
W, H, DUR, FPS = 1080, 1920, 15, 30


def esc(s: str) -> str:
    """Escape text for ffmpeg drawtext (quotes, colons, apostrophes, commas)."""
    return (
        str(s)
        .replace("\\", "\\\\")
        .replace("'", "\\'")
        .replace(":", "\\:")
        .replace(",", "\\,")
        .replace("%", "\\%")
    )


def wrap(text: str, max_chars: int, max_lines: int = 3) -> str:
    """Greedy word wrap -> up to max_lines lines joined by real newlines."""
    words = str(text).split()
    lines, cur = [], ""
    for w in words:
        if not cur or len(cur) + 1 + len(w) <= max_chars:
            cur = w if not cur else cur + " " + w
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return "\n".join(lines[:max_lines])


def dt(text, fontsize, x, y, color="white", boxcolor="black@0.45", t_begin=0.0, t_end=15.0, borderw=14):
    """One drawtext filter segment. x/y use (w-text_w)/2 style centering when needed."""
    return (
        f"drawtext=fontfile='{FONT}':text='{esc(text)}':fontsize={fontsize}:"
        f"fontcolor={color}:x={x}:y={y}:expansion=none:"
        f"box=1:boxcolor={boxcolor}:boxborderw={borderw}:"
        f"enable='between(t,{t_begin},{t_end})'"
    )


def dt_lines(text, fontsize, x, y_expr, color="white", boxcolor="black@0.45",
             t_begin=0.0, t_end=15.0, borderw=14):
    """Multiple drawtext filters, one per line, block-centered around y_expr."""
    lines = str(text).split("\n")
    n = len(lines)
    spacing = fontsize + 2 * borderw + 8
    out = []
    for i, line in enumerate(lines):
        off = (i - (n - 1) / 2) * spacing
        y = f"({y_expr}){off:+.0f}"
        out.append(dt(line, fontsize, x, y, color=color, boxcolor=boxcolor,
                      t_begin=t_begin, t_end=t_end, borderw=borderw))
    return out


def render_one(script: dict, out: Path) -> bool:
    price = script.get("price", "")
    orig = script.get("original_price")
    disc = script.get("discount", "")
    rating = script.get("rating")
    sold = script.get("sold")

    # Harga 0/tidak ada -> jangan tampilkan "Rp 0", ganti CTA
    price_text = price if price not in ("", "Rp 0", "Rp 0.0", None) else "Cek harga terbaru di link!"

    def sold_fmt(n):
        if not n:
            return ""
        n = float(n)
        return f"{n/1000:.1f}rb" if n >= 1000 else str(int(n))

    cx = "(w-text_w)/2"
    filters = []
    filters += dt_lines(wrap(script["hook"], 30), 64, cx, "(h-text_h)/2-480", color="yellow", t_begin=0, t_end=4)
    filters += dt_lines(wrap(script["product"], 34), 56, cx, "(h-text_h)/2-200", t_begin=4, t_end=8)
    filters += [dt(price_text + ("  " + disc if disc else ""), 72, cx, "(h-text_h)/2+60", color="yellow", t_begin=8, t_end=12)]
    filters += dt_lines(wrap(script["cta"], 40), 48, cx, "h-360", color="lime", t_begin=12, t_end=15)
    filters += [dt("@cekharga.id", 36, cx, "h-100", color="white@0.8", t_begin=0, t_end=15, boxcolor="black@0.3")]
    if rating:
        filters.append(dt(f"Rating {rating}  |  {sold_fmt(sold)} terjual", 44, cx, "(h-text_h)/2+240", t_begin=12, t_end=15))
    filters = [f for f in filters if f]

    vf = ",".join(filters)
    cmd = [
        "ffmpeg", "-y",
        "-f", "lavfi", "-i", f"color=c=#111827:s={W}x{H}:d={DUR}:r={FPS}",
        "-vf", vf,
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        str(out),
    ]
    r = subprocess.run(cmd, capture_output=True, text=True, cwd=str(ROOT))
    if r.returncode != 0:
        print(f"  ✗ {script['id']}: {r.stderr[-600:]}")
        return False
    print(f"  ✓ {script['id']} -> {out.name} ({out.stat().st_size // 1024} KB)")
    return True


def main():
    scripts = sorted(SCRIPTS_DIR.glob("*.json"))
    scripts = [p for p in scripts if p.name != "_batch.json"]
    if not scripts:
        print(f"No script JSONs found in {SCRIPTS_DIR}. Run generate_video.py first.")
        return
    print(f"Rendering {len(scripts)} video(s) → {OUT_VIDEOS}")
    ok = 0
    for sp in scripts:
        data = json.loads(sp.read_text(encoding="utf-8"))
        out = OUT_VIDEOS / f"{data['id']}.mp4"
        if render_one(data, out):
            ok += 1
    print(f"Done: {ok}/{len(scripts)} rendered.")


if __name__ == "__main__":
    main()
