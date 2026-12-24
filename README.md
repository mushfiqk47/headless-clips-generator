# Headless Clips Generator

Headless, resumable pipeline that turns YouTube, Twitch, Kick, or local videos into safe-zone `9:16` vertical clips (`1080x1920`) with catchy hook cards, color emojis, 3-word `Inter` captions, rubric-scored highlight selection (`0-100`), Markdown memory logs, and cross-platform upload adapters (TikTok, Instagram Reels, YouTube Shorts).

For AI agent operating rules and invariants, see [AGENTS.md](AGENTS.md). For DOM selector troubleshooting, see [docs/browser-flows.md](docs/browser-flows.md).

## Features

- **Ingest & split**: `yt-dlp` (with `curl_cffi` impersonation for Kick and `node` JS runtime for YouTube) plus automatic `SPLIT_MINUTES=60` chunking.
- **Fast local ASR**: `parakeet.cpp` CUDA DLL (`fluid-speech-pro-q8_0.gguf`) paired with `silero-vad-f16.gguf` in an isolated subprocess worker, cached to `transcripts/`.
- **Universal highlight prompt + Min-Max rubric (`0-100`)**: `prompts/highlight_system.md` works on any video genre and scores clips across 5 weighted criteria (`hook_strength` 30 + `payoff_retention` 25 + `standalone_clarity` 20 + `emotion_shareability` 15 + `pacing_tightness` 10), verified in Python and snapped to word boundaries.
- **9:16 safe-zone rendering**: Hardware auto-fallback (`h264_nvenc` -> `h264_videotoolbox` -> `h264_qsv` -> `h264_amf` -> `libx264`), Pillow hook card with cached Twemoji color emojis (`y = 300..528`), 16:9 frame (`y = 546..1154`), and `libass` 3-word `Inter` captions (`60px`, active word `#FACC15`) above the IG/YT bottom `672px` UI zone (`y = 1248`).
- **Optional facecam detector**: `cv2` + YuNet behind `FACECAM_DETECT=0` (off by default).
- **Markdown memory & ledgers**: Human-readable state under `memory/` (`status.md`, `sources.md`, `clips.md`, `runs.md`) plus append-only upload ledgers (`upload_log.md`, `instagram_upload_log.md`, `youtube_upload_log.md`) that block duplicate posts and preserve `UNKNOWN` review states.
- **Multi-platform publishing**: Shared `browser-use` CDP runner driving TikTok Studio, Instagram Reels, and YouTube Shorts (`DRY_RUN=1` by default).

## Setup

1. Ensure `ffmpeg`, `ffprobe`, `yt-dlp`, `node`, and `browser-use` are on `PATH`, and Python has `curl-cffi`, `pillow`, `opencv-python`, `numpy`, `openai`, and `python-dotenv`.
2. Copy `.env.example` to `.env`, add your provider credentials, and set any machine-specific paths (shell environment variables override `.env`). Keep `.env` local; Git ignores it.
3. Verify everything in one command:

```powershell
python clipper.py doctor
```

## Usage

```powershell
# Scan Video/ and generate clips using .env defaults
python clipper.py run

# Download a YouTube, Twitch, or Kick VOD, split if >60 min, score, and render
python clipper.py run "https://www.twitch.tv/videos/123456789" --max-clips 5

# Target a specific score band (0-100) and clip duration (seconds)
python clipper.py run --min-score 80 --max-score 100 --min-sec 25 --max-sec 65

# Re-score a cached transcript without re-transcribing or rendering
python clipper.py score "Video/my_video.mp4" --min-score 75 --max-score 100 --force

# Force re-score or re-render during run
python clipper.py run --force-score --force-render

# Stage one clip on each platform without posting (requires logged-in Chrome + remote debugging)
python clipper.py upload --platform tiktok,instagram,youtube --dry-run --limit 1

# Publish one clip live
python clipper.py upload --platform tiktok --live --limit 1

# Refresh and print Markdown dashboard
python clipper.py status
```

## Rubric & Min-Max Config (`.env`)

| Variable | Default | Purpose |
| --- | --- | --- |
| `HIGHLIGHT_PROMPT_FILE` | `prompts/highlight_system.md` | Editable universal prompt & rubric |
| `MIN_HIGHLIGHT_SCORE` | `70` | Minimum accepted `0-100` rubric score |
| `MAX_HIGHLIGHT_SCORE` | `100` | Maximum accepted `0-100` rubric score |
| `MIN_CLIP_SECONDS` / `MAX_CLIP_SECONDS` | `20` / `75` | Clip duration bounds |
| `NVENC_PRESET` / `NVENC_CQ` | `p6` / `24` | RTX encoder tuning (`-maxrate 8M -bufsize 16M`) |
| `CAPTION_FONT_SIZE` / `CAPTION_WORDS_PER_LINE` | `60` / `3` | `Inter` Bold caption size at `1080x1920` and chunk size |
| `FACECAM_DETECT` | `0` | Optional YuNet bounding-box detection (`0` = off) |
| `DRY_RUN` / `IG_DRY_RUN` / `YT_DRY_RUN` | `1` | Safe staging default across all platforms |

## Directory Structure

```text
clipper.py                  # CLI entry point
AGENTS.md                   # AI agent operating rules and invariants
prompts/highlight_system.md # Universal best-clip finder prompt + 0-100 rubric
pipeline/                   # Composable headless modules + platform adapters
docs/browser-flows.md       # Selector and CDP failure playbook
assets/fonts/               # Static Inter Bold/ExtraBold/Black TTFs
memory/                     # Auto-updated Markdown state and run history
model/                      # fluid-speech-pro-q8_0.gguf + silero-vad-f16.gguf
parakeet-v0.6.1/            # parakeet.dll + CUDA 12 runtime + C header
Video/                      # Local input videos
downloads/                  # Downloaded VODs and 60-min split chunks
transcripts/                # Cached word-timestamp JSON + highlight JSON
clips/                      # Rendered 9:16 MP4s ready to upload
graphify-out/               # Knowledge graph (HTML, JSON, GRAPH_REPORT.md)
```
