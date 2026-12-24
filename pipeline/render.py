from pathlib import Path
import re
import subprocess
import urllib.request

from PIL import Image, ImageDraw, ImageFont

from pipeline.config import Config
from pipeline.ffmpeg_tools import pick_encoder, require_tools, video_encode_args

TWEMOJI_CDN = "https://cdn.jsdelivr.net/gh/jdecked/twemoji@15.1.0/assets/72x72/{code}.png"
# Match common emoji ranges including variation selectors and ZWJ sequences.
EMOJI_RE = re.compile(
    r"((?:[\U0001F000-\U0001FAFF\u2600-\u27BF\u2300-\u23FF\u2B50\u203C\u2049\u2139\u25AA-\u25FE]"
    r"(?:\uFE0F|\U0001F3FB-\U0001F3FF)?)"
    r"(?:\u200D(?:[\U0001F000-\U0001FAFF\u2600-\u27BF\u2300-\u23FF\u2B50]"
    r"(?:\uFE0F|\U0001F3FB-\U0001F3FF)?))*)"
)


def _hex_to_ass_color(hex_rgb: str) -> str:
    h = hex_rgb.lstrip("#")
    if len(h) != 6:
        return "&H0015CCFA&"
    r, g, b = h[0:2], h[2:4], h[4:6]
    return f"&H00{b}{g}{r}&".upper()


def _ff_escape(path: Path) -> str:
    s = path.resolve().as_posix()
    return s.replace("\\", "/").replace(":", "\\:").replace("'", "\\'")


def _ass_time(sec: float) -> str:
    sec = max(0.0, sec)
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = int(sec % 60)
    cs = int(round((sec - int(sec)) * 100))
    if cs >= 100:
        cs -= 100
        s += 1
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def _fetch_twemoji(emoji: str, cache_dir: Path) -> Path | None:
    cache_dir.mkdir(parents=True, exist_ok=True)
    codes = [f"{ord(ch):x}" for ch in emoji if ord(ch) != 0xFE0F]
    name = "-".join(codes)
    if not name:
        return None
    target = cache_dir / f"{name}.png"
    if target.exists() and target.stat().st_size > 0:
        return target
    try:
        req = urllib.request.Request(TWEMOJI_CDN.format(code=name), headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=8) as r:
            target.write_bytes(r.read())
        return target
    except Exception:
        # Retry with explicit FE0F when Twemoji omits stripped filenames.
        alt = "-".join(f"{ord(ch):x}" for ch in emoji)
        if alt == name:
            return None
        try:
            req = urllib.request.Request(TWEMOJI_CDN.format(code=alt), headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=8) as r:
                target.write_bytes(r.read())
            return target
        except Exception:
            return None


def _tokenize_emoji(text: str) -> list[tuple[str, bool]]:
    parts: list[tuple[str, bool]] = []
    pos = 0
    for m in EMOJI_RE.finditer(text):
        if m.start() > pos:
            parts.append((text[pos:m.start()], False))
        parts.append((m.group(0), True))
        pos = m.end()
    if pos < len(text):
        parts.append((text[pos:], False))
    return parts


def _measure_runs(draw: ImageDraw.ImageDraw, runs: list[tuple[str, bool]], font: ImageFont.FreeTypeFont, emoji_px: int) -> int:
    total = 0
    for text, is_emoji in runs:
        if is_emoji:
            total += emoji_px + 4
        else:
            bbox = draw.textbbox((0, 0), text, font=font)
            total += bbox[2] - bbox[0]
    return total


def _wrap_line(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, max_w: int, emoji_px: int) -> list[str]:
    words = text.split()
    if not words:
        return []
    lines: list[str] = []
    cur = words[0]
    for w in words[1:]:
        cand = f"{cur} {w}"
        if _measure_runs(draw, _tokenize_emoji(cand), font, emoji_px) <= max_w:
            cur = cand
        else:
            lines.append(cur)
            cur = w
    lines.append(cur)
    return lines


def _load_font(fonts_dir: Path, filename: str, size: int) -> ImageFont.FreeTypeFont:
    p = fonts_dir / filename
    if p.exists():
        return ImageFont.truetype(str(p), size)
    fallback = Path(r"C:\Windows\Fonts\arialbd.ttf")
    return ImageFont.truetype(str(fallback), size)


def layout_geometry(cfg: Config) -> dict[str, int]:
    video_w = cfg.output_width
    video_h = round(video_w * 9 / 16)
    if video_h % 2:
        video_h += 1
    safe_bottom_y = cfg.output_height - cfg.safe_bottom_px
    caption_band = max(92, int(cfg.caption_font_size * 1.55))
    # Shift the 16:9 frame up so hook, video, and 3-word captions stay clear of IG/YT red areas.
    video_y = min(
        safe_bottom_y - caption_band - video_h,
        (cfg.output_height - video_h) // 2,
    )
    video_y = max(cfg.safe_top_px + 120, video_y)
    if video_y % 2:
        video_y -= 1
    return {
        "video_w": video_w,
        "video_h": video_h,
        "video_y": video_y,
        "video_bottom": video_y + video_h,
        "safe_bottom_y": safe_bottom_y,
        "hook_top": cfg.safe_top_px + 12,
        "hook_bottom": video_y - 18,
    }


def render_hook_png(cfg: Config, hook_line1: str, hook_line2: str, hook_accent: str, out_png: Path) -> Path:
    geo = layout_geometry(cfg)
    img = Image.new("RGBA", (cfg.output_width, cfg.output_height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    max_w = cfg.output_width - 180
    font_size = cfg.hook_font_size
    available_h = max(80, geo["hook_bottom"] - geo["hook_top"])

    # Shrink slightly if a long hook would crowd the top red zone or the video edge.
    while font_size >= 34:
        font = _load_font(cfg.fonts_dir, "Inter-ExtraBold.ttf", font_size)
        accent_font = _load_font(cfg.fonts_dir, "Inter-Black.ttf", font_size + 2)
        emoji_px = int(font_size * 1.05)
        rows: list[tuple[str, str, ImageFont.FreeTypeFont]] = []
        for raw in (hook_line1, hook_line2):
            for ln in _wrap_line(draw, raw.strip(), font, max_w, emoji_px):
                rows.append((ln, "#FFFFFF", font))
        if hook_accent.strip():
            for ln in _wrap_line(draw, hook_accent.strip(), accent_font, max_w, emoji_px):
                rows.append((ln, cfg.hook_accent_color, accent_font))
        line_h = int(font_size * 1.24)
        total_h = len(rows) * line_h
        if total_h <= available_h or font_size == 34:
            break
        font_size -= 2

    y = geo["hook_top"] + max(0, (available_h - total_h) // 2)
    fallback_emoji = None
    win_emoji = Path(r"C:\Windows\Fonts\seguiemj.ttf")
    if win_emoji.exists():
        fallback_emoji = ImageFont.truetype(str(win_emoji), emoji_px)

    for text, color, fnt in rows:
        runs = _tokenize_emoji(text)
        line_w = _measure_runs(draw, runs, fnt, emoji_px)
        x = (cfg.output_width - line_w) // 2
        for seg, is_emoji in runs:
            if is_emoji:
                epng = _fetch_twemoji(seg, cfg.emoji_cache_dir)
                if epng:
                    eimg = Image.open(epng).convert("RGBA").resize((emoji_px, emoji_px), Image.Resampling.LANCZOS)
                    img.alpha_composite(eimg, (int(x), int(y + (line_h - emoji_px) * 0.35)))
                elif fallback_emoji:
                    draw.text((x, y), seg, font=fallback_emoji, embedded_color=True)
                x += emoji_px + 4
            else:
                draw.text((x, y), seg, font=fnt, fill=color, stroke_width=2, stroke_fill="#000000")
                bbox = draw.textbbox((0, 0), seg, font=fnt)
                x += bbox[2] - bbox[0]
        y += line_h

    out_png.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_png)
    return out_png


def _ass_escape(text: str) -> str:
    return text.replace("\\", "").replace("{", "(").replace("}", ")").replace("\n", " ")


def build_three_word_ass(cfg: Config, words: list[dict], clip_start: float, clip_end: float, out_ass: Path) -> Path:
    geo = layout_geometry(cfg)
    clip_words = [
        {
            "w": w["w"].strip(),
            "start": max(0.0, w["start"] - clip_start),
            "end": max(0.05, min(clip_end - clip_start, w["end"] - clip_start)),
        }
        for w in words
        if w["end"] > clip_start and w["start"] < clip_end and w["w"].strip()
    ]

    hi = _hex_to_ass_color(cfg.caption_highlight_color)
    # Center the caption baseline cleanly below the 16:9 frame and above the IG/YT bottom red line.
    margin_v = cfg.output_height - (geo["safe_bottom_y"] - 10)
    margin_lr = max(cfg.safe_left_px, 80)

    header = [
        "[Script Info]",
        "ScriptType: v4.00+",
        f"PlayResX: {cfg.output_width}",
        f"PlayResY: {cfg.output_height}",
        "WrapStyle: 2",
        "ScaledBorderAndShadow: yes",
        "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding",
        f"Style: Default,{cfg.caption_font},{cfg.caption_font_size},&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,"
        f"-1,0,0,0,100,100,0,0,1,4,0,2,{margin_lr},{margin_lr},{margin_v},1",
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]

    chunk_n = max(1, cfg.caption_words_per_line)
    events: list[str] = []
    for i in range(0, len(clip_words), chunk_n):
        group = clip_words[i:i + chunk_n]
        for active_idx, cur in enumerate(group):
            t0 = cur["start"]
            t1 = group[active_idx + 1]["start"] if active_idx + 1 < len(group) else cur["end"]
            if t1 <= t0:
                t1 = t0 + 0.12
            parts = []
            for j, item in enumerate(group):
                safe_w = _ass_escape(item["w"])
                if j == active_idx:
                    parts.append(f"{{\\c{hi}}}{safe_w}{{\\c&H00FFFFFF&}}")
                else:
                    parts.append(safe_w)
            events.append(f"Dialogue: 0,{_ass_time(t0)},{_ass_time(t1)},Default,,0,0,0,,{' '.join(parts)}")

    out_ass.parent.mkdir(parents=True, exist_ok=True)
    out_ass.write_text("\n".join(header + events) + "\n", encoding="utf-8")
    return out_ass


def render_clip(
    cfg: Config,
    source_path: Path,
    words: list[dict],
    clip: dict,
    out_mp4: Path,
    encoder: str | None = None,
) -> dict:
    require_tools("ffmpeg")
    enc = encoder or pick_encoder(cfg.video_encoder)
    geo = layout_geometry(cfg)
    start = float(clip["start"])
    end = float(clip["end"])
    dur = round(end - start, 3)

    work = cfg.transcripts_dir / "_render"
    work.mkdir(parents=True, exist_ok=True)
    hook_png = work / f"{out_mp4.stem}_hook.png"
    ass_path = work / f"{out_mp4.stem}.ass"

    render_hook_png(cfg, clip.get("hook_line1", ""), clip.get("hook_line2", ""), clip.get("hook_accent", ""), hook_png)
    build_three_word_ass(cfg, words, start, end, ass_path)

    fonts_esc = _ff_escape(cfg.fonts_dir)
    ass_esc = _ff_escape(ass_path)
    filter_complex = (
        f"[0:v]scale={geo['video_w']}:{geo['video_h']}:force_original_aspect_ratio=decrease,"
        f"pad={cfg.output_width}:{cfg.output_height}:(ow-iw)/2:{geo['video_y']}:color=black[base];"
        f"[base][1:v]overlay=0:0[hooked];"
        f"[hooked]ass='{ass_esc}':fontsdir='{fonts_esc}'[vout]"
    )

    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
        "-ss", str(start), "-t", str(dur), "-i", str(source_path),
        "-i", str(hook_png),
        "-filter_complex", filter_complex,
        "-map", "[vout]", "-map", "0:a:0",
        *video_encode_args(enc, cfg.nvenc_preset, cfg.nvenc_cq),
        "-af", "loudnorm=I=-14:TP=-1.5:LRA=11",
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
        "-movflags", "+faststart",
        str(out_mp4),
    ]
    subprocess.run(cmd, check=True)
    hook_png.unlink(missing_ok=True)
    ass_path.unlink(missing_ok=True)
    return {"path": out_mp4, "encoder": enc, "duration": dur, "geometry": geo}
