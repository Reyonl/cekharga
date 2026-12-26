#!/usr/bin/env python3
"""Render 9:16 vertical videos (MP4) from generated script JSONs using ffmpeg.

MEDIA POLICY (strict, per user requirement):
- media.status in {verified, vision_verified, user_provided} + file exists -> use REAL product image as background.
- media.status in {not_found, rejected_mismatch} or no file -> render text-only video with explicit notice
  "FOTO ASLI PRODUK TIDAK DITEMUKAN". NO generic/illustrative substitute ever.
- Provenance recorded per-product in data/products.json media block.
"""
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = ROOT / "output" / "scripts"
OUT_VIDEOS = ROOT / "output" / "videos"
OUT_VIDEOS.mkdir(parents=True, exist_ok=True)
DATA = ROOT / "data" / "products.json"

FONT = "assets/fonts/arialbd.ttf"
W, H, DUR, FPS = 1080, 1920, 15, 30

USE_IMAGE_STATUSES = {"verified", "vision_verified", "user_provided"}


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


def load_media_map() -> dict:
    """id -> {status, file_path} from products.json."""
    try:
        data = json.loads(DATA.read_text(encoding="utf-8"))
    except Exception:
        return {}
    out = {}
    for l in data.get("affiliate", {}).get("links", []):
        m = l.get("media", {})
        out[l.get("id", "")] = {"status": m.get("status", ""), "file_path": m.get("file_path", "")}
    return out


def build_text_filters(script, price_text, sold_fmt, cx, y_hook, y_prod, y_price, y_rate, y_cta, y_water):
    """Common drawtext segments (used by both layouts)."""
    rating = script.get("rating")
    sold = script.get("sold")
    f = []
    f += dt_lines(wrap(script["hook"], 30), 60, cx, y_hook, color="yellow", t_begin=0, t_end=4)
    f += dt_lines(wrap(script["product"], 34), 52, cx, y_prod, t_begin=4, t_end=8)
    f += [dt(price_text + ("  " + script.get("discount", "") if script.get("discount") else ""), 70, cx, y_price, color="yellow", t_begin=8, t_end=12)]
    rate_text = f"Rating {rating}  |  {sold_fmt(sold)} terjual" if rating else ""
    f += [dt(rate_text, 44, cx, y_rate, t_begin=12, t_end=15)] if rate_text else []
    f += dt_lines(wrap(script["cta"], 40), 46, cx, y_cta, color="lime", t_begin=12, t_end=15)
    f += [dt("@cekharga.id", 36, cx, y_water, color="white@0.8", t_begin=0, t_end=15, boxcolor="black@0.3")]
    return [x for x in f if x]


def render_one(script: dict, out: Path, media: dict) -> bool:
    price = script.get("price", "")
    price_text = price if price not in ("", "Rp 0", "Rp 0.0", None) else "Cek harga terbaru di link!"

    def sold_fmt(n):
        if not n:
            return ""
        n = float(n)
        return f"{n/1000:.1f}rb" if n >= 1000 else str(int(n))

    cx = "(w-text_w)/2"
    use_image = media.get("status") in USE_IMAGE_STATUSES and bool(media.get("file_path"))
    img_path = ROOT / media["file_path"] if use_image else None
    if use_image and not Path(img_path).exists():
        use_image = False

    if use_image:
        # inputs: [0]=product image, [1]=color bg
        # image: scale to cover 1080x1150 area, crop centered, overlay at top
        img_pre = "[0:v]scale=1080:1150:force_original_aspect_ratio=increase,crop=1080:1150[img]"
        ovl = "[1:v][img]overlay=0:0"
        txts = build_text_filters(script, price_text, sold_fmt, cx,
                                  y_hook="1250", y_prod="1400", y_price="1560",
                                  y_rate="1690", y_cta="1800", y_water="h-90")
        vf = img_pre + ";" + ovl + "," + ",".join(txts) + ",format=yuv420p[outv]"
        cmd = ["ffmpeg", "-y", "-i", str(img_path)]
        vf_opt = ["-filter_complex", vf, "-map", "[outv]"]
    else:
        # text-only + explicit honest notice
        notice = dt("FOTO ASLI PRODUK TIDAK DITEMUKAN", 40, cx, "180", color="red",
                    t_begin=0, t_end=15, boxcolor="black@0.5")
        txts = [notice] + build_text_filters(script, price_text, sold_fmt, cx,
                                             y_hook="(h-text_h)/2-480", y_prod="(h-text_h)/2-200",
                                             y_price="(h-text_h)/2+60", y_rate="(h-text_h)/2+240",
                                             y_cta="h-360", y_water="h-100")
        vf = ",".join(txts)
        cmd = ["ffmpeg", "-y"]
        vf_opt = ["-vf", vf]

    cmd += [
        "-f", "lavfi", "-i", f"color=c=#111827:s={W}x{H}:d={DUR}:r={FPS}",
    ] + vf_opt + [
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        str(out),
    ]
    r = subprocess.run(cmd, capture_output=True, text=True, cwd=str(ROOT))
    if r.returncode != 0:
        print(f"  ✗ {script['id']}: {r.stderr[-600:]}")
        return False
    tag = "IMG" if use_image else "NOTICE"
    print(f"  ✓ {script['id']} [{tag}] -> {out.name} ({out.stat().st_size // 1024} KB)")
    return True


def main():
    scripts = sorted(SCRIPTS_DIR.glob("*.json"))
    scripts = [p for p in scripts if p.name not in ("_batch.json", "fetched_manifest.json")]
    if not scripts:
        print(f"No script JSONs found in {SCRIPTS_DIR}. Run generate_video.py first.")
        return
    media_map = load_media_map()
    print(f"Rendering {len(scripts)} video(s) → {OUT_VIDEOS}")
    ok = 0
    for sp in scripts:
        data = json.loads(sp.read_text(encoding="utf-8"))
        if "id" not in data:
            continue
        out = OUT_VIDEOS / f"{data['id']}.mp4"
        if render_one(data, out, media_map.get(data["id"], {})):
            ok += 1
    print(f"Done: {ok}/{len(scripts)} rendered.")


if __name__ == "__main__":
    main()