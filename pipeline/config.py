from dataclasses import dataclass
from pathlib import Path
import os

ROOT_DIR = Path(__file__).resolve().parent.parent


def load_env(path: Path | None = None) -> None:
    env_file = path or (ROOT_DIR / ".env")
    if not env_file.exists():
        return
    for raw in env_file.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, val = line.partition("=")
        os.environ.setdefault(key.strip(), val.strip().strip('"').strip("'"))


def _get_path(name: str, default: Path) -> Path:
    val = os.environ.get(name, "").strip()
    return Path(val) if val else default


def _get_int(name: str, default: int) -> int:
    val = os.environ.get(name, "").strip()
    return int(val) if val else default


def _get_float(name: str, default: float) -> float:
    val = os.environ.get(name, "").strip()
    return float(val) if val else default


def _get_bool(name: str, default: bool) -> bool:
    val = os.environ.get(name, "").strip().lower()
    if not val:
        return default
    return val in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Config:
    project_dir: Path
    video_input_dir: Path
    downloads_dir: Path
    transcripts_dir: Path
    clips_dir: Path
    memory_dir: Path
    fonts_dir: Path
    emoji_cache_dir: Path
    description_file: Path

    split_minutes: float
    download_quality: int
    cookies_from_browser: str
    ytdlp_impersonate: str
    ytdlp_js_runtime: str

    parakeet_dir: Path
    asr_model_path: Path
    vad_model_path: Path
    asr_chunk_seconds: int

    llm_base_url: str
    llm_model: str
    llm_api_key: str
    highlight_prompt_file: Path
    min_clip_seconds: int
    max_clip_seconds: int
    max_clips_per_chunk: int
    min_highlight_score: int
    max_highlight_score: int

    video_encoder: str
    nvenc_preset: str
    nvenc_cq: int
    output_width: int
    output_height: int
    safe_top_px: int
    safe_bottom_px: int
    safe_left_px: int
    safe_right_px: int
    caption_font: str
    caption_words_per_line: int
    caption_font_size: int
    caption_highlight_color: str
    hook_font_size: int
    hook_accent_color: str

    facecam_detect: bool
    yunet_model_path: str

    upload_platforms: tuple[str, ...]
    tiktok_ledger: Path
    ig_ledger: Path
    yt_ledger: Path
    ig_profile_url: str
    yt_channel_handle: str
    pacing: dict[str, int]
    daily_limit: dict[str, int]
    dry_run: dict[str, bool]
    music_wait: int
    ig_upload_wait: int
    yt_upload_wait: int

    def ledger_for(self, platform: str) -> Path:
        return {
            "tiktok": self.tiktok_ledger,
            "instagram": self.ig_ledger,
            "youtube": self.yt_ledger,
        }[platform]

    def ensure_dirs(self) -> None:
        for d in (
            self.video_input_dir,
            self.downloads_dir,
            self.transcripts_dir,
            self.clips_dir,
            self.memory_dir,
            self.fonts_dir,
            self.emoji_cache_dir,
        ):
            d.mkdir(parents=True, exist_ok=True)


def load_config(env_path: Path | None = None) -> Config:
    load_env(env_path)
    project_dir = _get_path("PROJECT_DIR", ROOT_DIR)
    platforms = tuple(
        p.strip().lower()
        for p in os.environ.get("UPLOAD_PLATFORMS", "tiktok,instagram,youtube").split(",")
        if p.strip()
    )
    return Config(
        project_dir=project_dir,
        video_input_dir=_get_path("VIDEO_INPUT_DIR", project_dir / "Video"),
        downloads_dir=_get_path("DOWNLOADS_DIR", project_dir / "downloads"),
        transcripts_dir=_get_path("TRANSCRIPTS_DIR", project_dir / "transcripts"),
        clips_dir=_get_path("CLIPS_DIR", project_dir / "clips"),
        memory_dir=_get_path("MEMORY_DIR", project_dir / "memory"),
        fonts_dir=_get_path("FONTS_DIR", project_dir / "assets" / "fonts"),
        emoji_cache_dir=_get_path("EMOJI_CACHE_DIR", project_dir / "assets" / "emoji"),
        description_file=_get_path("DESCRIPTION_FILE", project_dir / "description.txt"),
        split_minutes=_get_float("SPLIT_MINUTES", 60.0),
        download_quality=_get_int("DOWNLOAD_QUALITY", 1080),
        cookies_from_browser=os.environ.get("COOKIES_FROM_BROWSER", "").strip(),
        ytdlp_impersonate=os.environ.get("YTDLP_IMPERSONATE", "chrome").strip(),
        ytdlp_js_runtime=os.environ.get("YTDLP_JS_RUNTIME", "node").strip(),
        parakeet_dir=_get_path("PARAKEET_DIR", project_dir / "parakeet-v0.6.1"),
        asr_model_path=_get_path("ASR_MODEL_PATH", project_dir / "model" / "fluid-speech-pro-q8_0.gguf"),
        vad_model_path=_get_path("VAD_MODEL_PATH", project_dir / "model" / "silero-vad-f16.gguf"),
        asr_chunk_seconds=_get_int("ASR_CHUNK_SECONDS", 30),
        llm_base_url=os.environ.get("LLM_BASE_URL", "http://localhost:20128/v1").strip(),
        llm_model=os.environ.get("LLM_MODEL", "cx/gpt-6-luna").strip(),
        llm_api_key=os.environ.get("LLM_API_KEY", "").strip(),
        highlight_prompt_file=_get_path("HIGHLIGHT_PROMPT_FILE", project_dir / "prompts" / "highlight_system.md"),
        min_clip_seconds=_get_int("MIN_CLIP_SECONDS", 20),
        max_clip_seconds=_get_int("MAX_CLIP_SECONDS", 75),
        max_clips_per_chunk=_get_int("MAX_CLIPS_PER_CHUNK", 6),
        min_highlight_score=_get_int("MIN_HIGHLIGHT_SCORE", 70),
        max_highlight_score=_get_int("MAX_HIGHLIGHT_SCORE", 100),
        video_encoder=os.environ.get("VIDEO_ENCODER", "auto").strip().lower(),
        nvenc_preset=os.environ.get("NVENC_PRESET", "p6").strip(),
        nvenc_cq=_get_int("NVENC_CQ", 24),
        output_width=_get_int("OUTPUT_WIDTH", 1080),
        output_height=_get_int("OUTPUT_HEIGHT", 1920),
        safe_top_px=_get_int("SAFE_TOP_PX", 288),
        safe_bottom_px=_get_int("SAFE_BOTTOM_PX", 672),
        safe_left_px=_get_int("SAFE_LEFT_PX", 65),
        safe_right_px=_get_int("SAFE_RIGHT_PX", 205),
        caption_font=os.environ.get("CAPTION_FONT", "Inter").strip(),
        caption_words_per_line=_get_int("CAPTION_WORDS_PER_LINE", 3),
        caption_font_size=_get_int("CAPTION_FONT_SIZE", 60),
        caption_highlight_color=os.environ.get("CAPTION_HIGHLIGHT_COLOR", "#FACC15").strip(),
        hook_font_size=_get_int("HOOK_FONT_SIZE", 52),
        hook_accent_color=os.environ.get("HOOK_ACCENT_COLOR", "#FACC15").strip(),
        facecam_detect=_get_bool("FACECAM_DETECT", False),
        yunet_model_path=os.environ.get("YUNET_MODEL_PATH", "").strip(),
        upload_platforms=platforms,
        tiktok_ledger=_get_path("TIKTOK_LEDGER", project_dir / "upload_log.md"),
        ig_ledger=_get_path("IG_LEDGER", project_dir / "instagram_upload_log.md"),
        yt_ledger=_get_path("YT_LEDGER", project_dir / "youtube_upload_log.md"),
        ig_profile_url=os.environ.get("IG_PROFILE_URL", "").strip(),
        yt_channel_handle=os.environ.get("YT_CHANNEL_HANDLE", "").strip(),
        pacing={
            "tiktok": _get_int("PACING", 30),
            "instagram": _get_int("IG_PACING", 30),
            "youtube": _get_int("YT_PACING", 30),
        },
        daily_limit={
            "tiktok": _get_int("DAILY_LIMIT", 15),
            "instagram": _get_int("IG_DAILY_LIMIT", 50),
            "youtube": _get_int("YT_DAILY_LIMIT", 15),
        },
        dry_run={
            "tiktok": _get_bool("DRY_RUN", True),
            "instagram": _get_bool("IG_DRY_RUN", True),
            "youtube": _get_bool("YT_DRY_RUN", True),
        },
        music_wait=_get_int("MUSIC_WAIT", 45),
        ig_upload_wait=_get_int("IG_UPLOAD_WAIT", 600),
        yt_upload_wait=_get_int("YT_UPLOAD_WAIT", 600),
    )
