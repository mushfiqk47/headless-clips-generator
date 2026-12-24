from pathlib import Path
import json
import subprocess
import sys

from pipeline.config import Config
from pipeline.ffmpeg_tools import extract_wav_16k


def transcript_cache_path(cfg: Config, source_id: str, chunk_path: Path) -> Path:
    st = chunk_path.stat()
    tag = f"{source_id}_{chunk_path.stem}_{st.st_size}"
    return cfg.transcripts_dir / f"{tag}.json"


def transcribe_media(cfg: Config, source_id: str, media_path: Path) -> dict:
    cfg.transcripts_dir.mkdir(parents=True, exist_ok=True)
    cache_path = transcript_cache_path(cfg, source_id, media_path)
    if cache_path.exists() and cache_path.stat().st_size > 0:
        return json.loads(cache_path.read_text(encoding="utf-8"))

    wav_path = cfg.transcripts_dir / f"{cache_path.stem}.wav"
    if not wav_path.exists() or wav_path.stat().st_size == 0:
        extract_wav_16k(media_path, wav_path)

    cmd = [
        sys.executable, "-m", "pipeline.transcribe_worker",
        "--parakeet-dir", str(cfg.parakeet_dir),
        "--model", str(cfg.asr_model_path),
        "--vad", str(cfg.vad_model_path) if cfg.vad_model_path.exists() else "",
        "--wav", str(wav_path),
        "--out", str(cache_path),
        "--max-segment", str(cfg.asr_chunk_seconds),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=str(cfg.project_dir))
    # Windows DLL_PROCESS_DETACH can abort with 0xC0000409 after the worker already flushed output.
    cuda_teardown_only = (
        res.returncode == 3221226505
        and "OK words=" in res.stdout
        and "driver shutting down" in res.stderr
        and cache_path.exists()
        and cache_path.stat().st_size > 0
    )
    if (res.returncode != 0 and not cuda_teardown_only) or not cache_path.exists():
        raise RuntimeError(f"Transcription failed (rc={res.returncode}): {res.stderr.strip() or res.stdout.strip()}")

    data = json.loads(cache_path.read_text(encoding="utf-8"))
    if not data.get("words"):
        raise RuntimeError(f"Transcription returned zero words for {media_path.name}")
    # Drop extracted PCM WAV once JSON is persisted to keep disk usage small.
    wav_path.unlink(missing_ok=True)
    return data
