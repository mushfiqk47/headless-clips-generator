from pathlib import Path
import json
import shutil
import subprocess
import sys

VIDEO_EXTS = {".mp4", ".mkv", ".mov", ".avi", ".webm", ".m4v", ".ts", ".flv"}
ENCODER_ORDER = ("h264_nvenc", "h264_videotoolbox", "h264_qsv", "h264_amf", "libx264")


def require_tools(*names: str) -> None:
    missing = [n for n in names if not shutil.which(n)]
    if missing:
        raise RuntimeError(f"Missing required tool(s) on PATH: {', '.join(missing)}")


def probe_media(path: Path) -> dict:
    require_tools("ffprobe")
    res = subprocess.run(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration,size",
            "-show_entries", "stream=codec_type,codec_name,width,height,r_frame_rate,sample_rate,channels",
            "-of", "json", str(path),
        ],
        capture_output=True, text=True, check=True,
    )
    info = json.loads(res.stdout)
    streams = info.get("streams", [])
    v = next((s for s in streams if s.get("codec_type") == "video"), {})
    a = next((s for s in streams if s.get("codec_type") == "audio"), {})
    return {
        "duration": float(info["format"]["duration"]),
        "size": int(info["format"].get("size", path.stat().st_size)),
        "width": int(v.get("width", 0)),
        "height": int(v.get("height", 0)),
        "video_codec": v.get("codec_name", ""),
        "audio_codec": a.get("codec_name", ""),
        "has_audio": bool(a),
    }


def list_h264_encoders() -> set[str]:
    require_tools("ffmpeg")
    res = subprocess.run(
        ["ffmpeg", "-hide_banner", "-encoders"],
        capture_output=True, text=True, check=True,
    )
    found: set[str] = set()
    for line in res.stdout.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[1] in ENCODER_ORDER:
            found.add(parts[1])
    return found


def pick_encoder(preferred: str = "auto") -> str:
    available = list_h264_encoders()
    if preferred and preferred != "auto":
        if preferred in available:
            return preferred
        if preferred == "cpu" and "libx264" in available:
            return "libx264"
        raise RuntimeError(f"Requested encoder '{preferred}' not available (have: {sorted(available)})")
    for enc in ENCODER_ORDER:
        if enc in available:
            # Verify hardware encoders actually initialize on this driver before committing.
            if enc == "libx264" or _probe_encoder(enc):
                return enc
    return "libx264"


def _probe_encoder(enc: str) -> bool:
    res = subprocess.run(
        [
            "ffmpeg", "-hide_banner", "-loglevel", "error",
            "-f", "lavfi", "-i", "color=black:s=256x256:d=0.2",
            "-c:v", enc, "-frames:v", "2", "-f", "null", "-",
        ],
        capture_output=True,
    )
    return res.returncode == 0


def video_encode_args(encoder: str, nvenc_preset: str = "p6", nvenc_cq: int = 24) -> list[str]:
    if encoder == "h264_nvenc":
        return [
            "-c:v", "h264_nvenc", "-preset", nvenc_preset, "-tune", "hq",
            "-rc", "vbr", "-cq", str(nvenc_cq), "-b:v", "0",
            "-maxrate", "8M", "-bufsize", "16M",
            "-profile:v", "high", "-pix_fmt", "yuv420p",
        ]
    if encoder == "h264_videotoolbox":
        return ["-c:v", "h264_videotoolbox", "-q:v", "65", "-pix_fmt", "yuv420p"]
    if encoder == "h264_qsv":
        return ["-c:v", "h264_qsv", "-global_quality", "20", "-pix_fmt", "yuv420p"]
    if encoder == "h264_amf":
        return ["-c:v", "h264_amf", "-rc", "cqp", "-qp_i", "20", "-qp_p", "20", "-pix_fmt", "yuv420p"]
    return ["-c:v", "libx264", "-preset", "medium", "-crf", "19", "-profile:v", "high", "-pix_fmt", "yuv420p"]


def extract_wav_16k(src: Path, dst: Path) -> Path:
    require_tools("ffmpeg")
    dst.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
            "-i", str(src), "-vn", "-ac", "1", "-ar", "16000",
            "-c:a", "pcm_s16le", str(dst),
        ],
        check=True,
    )
    return dst


def split_video(src: Path, out_dir: Path, minutes: float, reencode: bool = False) -> list[Path]:
    require_tools("ffmpeg", "ffprobe")
    if minutes <= 0:
        raise ValueError("SPLIT_MINUTES must be > 0")
    total = probe_media(src)["duration"]
    seconds = int(minutes * 60)
    if total <= seconds + 1:
        return [src]

    out_dir.mkdir(parents=True, exist_ok=True)
    existing = sorted(out_dir.glob(f"{src.stem}_part*{src.suffix if not reencode else '.mp4'}"))
    if existing and all(p.stat().st_size > 0 for p in existing):
        return existing

    if reencode:
        start, part = 0, 1
        out: list[Path] = []
        while start < total:
            dst = out_dir / f"{src.stem}_part{part:03d}.mp4"
            subprocess.run(
                [
                    "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                    "-ss", str(start), "-i", str(src), "-t", str(seconds),
                    "-c:v", "libx264", "-crf", "23", "-preset", "fast",
                    "-c:a", "aac", str(dst),
                ],
                check=True,
            )
            out.append(dst)
            start += seconds
            part += 1
        return out

    pattern = out_dir / f"{src.stem}_part%03d{src.suffix}"
    subprocess.run(
        [
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
            "-i", str(src), "-map", "0", "-c", "copy",
            "-f", "segment", "-segment_time", str(seconds),
            "-reset_timestamps", "1", str(pattern),
        ],
        check=True,
    )
    return sorted(out_dir.glob(f"{src.stem}_part*{src.suffix}"))
