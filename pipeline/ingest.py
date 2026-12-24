from pathlib import Path
from urllib.parse import urlparse
import hashlib
import json
import re
import subprocess

from pipeline.config import Config
from pipeline.ffmpeg_tools import VIDEO_EXTS, probe_media, require_tools, split_video


def detect_platform(url: str) -> str:
    host = urlparse(url).netloc.lower()
    if "twitch.tv" in host:
        return "twitch"
    if "youtube.com" in host or "youtu.be" in host:
        return "youtube"
    if "kick.com" in host:
        return "kick"
    return "web"


def slug_id(value: str) -> str:
    digest = hashlib.sha1(value.encode("utf-8")).hexdigest()[:8]
    clean = re.sub(r"[^a-zA-Z0-9]+", "-", Path(value).stem).strip("-").lower()[:28]
    return f"{clean or 'video'}_{digest}"


def _ytdlp_base_cmd(cfg: Config) -> list[str]:
    cmd = ["yt-dlp", "--no-playlist", "--retries", "infinite", "--fragment-retries", "infinite"]
    if cfg.ytdlp_impersonate:
        cmd += ["--impersonate", cfg.ytdlp_impersonate]
    if cfg.ytdlp_js_runtime:
        cmd += ["--js-runtimes", cfg.ytdlp_js_runtime]
    if cfg.cookies_from_browser:
        cmd += ["--cookies-from-browser", cfg.cookies_from_browser]
    return cmd


def fetch_url(cfg: Config, url: str) -> dict:
    require_tools("yt-dlp", "ffmpeg")
    cfg.downloads_dir.mkdir(parents=True, exist_ok=True)
    fmt = f"bestvideo[height<={cfg.download_quality}]+bestaudio/best[height<={cfg.download_quality}]/best"
    template = str(cfg.downloads_dir / "%(uploader)s - %(title)s [%(id)s].%(ext)s")

    info_res = subprocess.run(
        [*_ytdlp_base_cmd(cfg), "--dump-single-json", "--skip-download", url],
        capture_output=True, text=True, encoding="utf-8", errors="replace", check=True,
    )
    meta = json.loads(info_res.stdout)
    expected = subprocess.run(
        [*_ytdlp_base_cmd(cfg), "-f", fmt, "-o", template, "--print", "after_move:filepath", "--no-simulate", url],
        capture_output=True, text=True, encoding="utf-8", errors="replace", check=True,
    )
    lines = [l.strip() for l in expected.stdout.splitlines() if l.strip()]
    media_path = Path(lines[-1])
    if not media_path.exists():
        # Fallback when yt-dlp skips an existing file and prints nothing new.
        vid = meta.get("id", "")
        matches = [p for p in cfg.downloads_dir.iterdir() if p.is_file() and f"[{vid}]" in p.name and p.suffix.lower() in VIDEO_EXTS]
        if not matches:
            raise RuntimeError(f"Download finished but output file not found for {url}")
        media_path = matches[0]

    info = probe_media(media_path)
    return {
        "source_id": f"{detect_platform(url)}_{meta.get('id') or slug_id(url)}",
        "platform": detect_platform(url),
        "title": meta.get("title") or media_path.stem,
        "duration_s": round(info["duration"], 1),
        "path": media_path,
        "url": url,
    }


def load_local(path: Path) -> dict:
    if not path.exists():
        raise FileNotFoundError(f"Video not found: {path}")
    info = probe_media(path)
    if not info["has_audio"]:
        raise RuntimeError(f"Video has no audio stream: {path}")
    return {
        "source_id": f"local_{slug_id(str(path.resolve()))}",
        "platform": "local",
        "title": path.stem,
        "duration_s": round(info["duration"], 1),
        "path": path.resolve(),
        "url": "",
    }


def list_input_videos(cfg: Config) -> list[Path]:
    if not cfg.video_input_dir.exists():
        return []
    return sorted(
        p for p in cfg.video_input_dir.iterdir()
        if p.is_file() and p.suffix.lower() in VIDEO_EXTS
    )


def ensure_chunks(cfg: Config, src: Path, reencode: bool = False) -> list[Path]:
    out_dir = cfg.downloads_dir / "split" / src.stem
    return split_video(src, out_dir, cfg.split_minutes, reencode=reencode)
