# AGENTS.md

This repository is operated primarily by AI agents. Keep changes surgical, read `memory/status.md` and `graphify-out/GRAPH_REPORT.md` before exploring broadly, and never bypass the safety rules below.

At the start of every session, read `graphify-out/GRAPH_REPORT.md` before inspecting any other project files.

## Quick Orientation

- Single entry point: `clipper.py` (`doctor | run | score | upload | status`)
- Single config: `.env` loaded by `pipeline/config.py` (shell env vars override `.env`). Template: `.env.example`.
- Universal clip prompt: `prompts/highlight_system.md` (works for any video genre, weighted `0-100` rubric).
- Persistent state (Markdown): `memory/status.md`, `memory/sources.md`, `memory/clips.md`, `memory/runs.md`, plus append-only root ledgers `upload_log.md`, `instagram_upload_log.md`, `youtube_upload_log.md`.
- Selector troubleshooting: `docs/browser-flows.md`.
- Knowledge graph: `graphify-out/` (query with `graphify query "<question>"` before scanning files manually).

## Module Map

| Path | Responsibility |
| --- | --- |
| `clipper.py` | Thin CLI wiring `doctor`, `run`, `score`, `upload`, `status` |
| `pipeline/config.py` | Frozen `Config` dataclass loaded from `.env` |
| `pipeline/memory.py` | Table upsert (`sources.md`, `clips.md`), run log, platform ledgers, `status.md` summary |
| `pipeline/ffmpeg_tools.py` | `ffprobe`, GPU encoder probe/fallback (`h264_nvenc` -> `videotoolbox` -> `qsv` -> `amf` -> `libx264`), 16 kHz WAV extraction, splitting |
| `pipeline/ingest.py` | `yt-dlp` (YouTube/Twitch/Kick with `curl_cffi` + `node`) and `SPLIT_MINUTES=60` chunking |
| `pipeline/transcribe.py` | Cached WAV->JSON orchestration over isolated worker subprocess |
| `pipeline/transcribe_worker.py` | Child process calling `parakeet.dll` + `fluid-speech-pro-q8_0.gguf` + `silero-vad-f16.gguf` |
| `pipeline/highlights.py` | Loads `prompts/highlight_system.md`, computes `0-100` rubric total in Python, enforces min/max score & duration, snaps cuts to word timestamps |
| `pipeline/render.py` | Pillow hook PNG (Inter + Twemoji color emojis), `libass` 3-word Inter captions, 9:16 safe-zone FFmpeg encode |
| `pipeline/facecam.py` | Optional YuNet facecam box detector (`FACECAM_DETECT=0` by default) |
| `pipeline/upload_runner.py` | Shared `browser-use` session runner, retries, pacing, daily limits, `RESULT|` ledger streaming |
| `pipeline/platforms/{tiktok,instagram,youtube}.py` | Platform DOM adapters |

## Standard Commands

```powershell
python clipper.py doctor
python clipper.py status
python clipper.py run
python clipper.py run "https://www.twitch.tv/videos/123456" --max-clips 4 --min-score 75 --max-score 100
python clipper.py score "Video/sample.mp4" --min-score 80 --max-score 100 --force
python clipper.py upload --platform tiktok,instagram,youtube --dry-run --limit 1
python clipper.py upload --platform tiktok --live --limit 1
```

## Non-Negotiable Invariants

1. **Secrets**: Never write `LLM_API_KEY` into code, `.env.example`, logs, docs, or chat output. Keep it only in `.env` (gitignored).
2. **Idempotency & double-post protection**: Never delete `POSTED` or `UNKNOWN` lines from `upload_log.md`, `instagram_upload_log.md`, or `youtube_upload_log.md`. `UNKNOWN` means the clip may already be live — verify in the browser before retrying.
3. **Dry-run first**: Keep `DRY_RUN=1` / `IG_DRY_RUN=1` / `YT_DRY_RUN=1` in `.env`. Pass `--live` only when publishing is explicitly authorized.
4. **Never inspect a live Chrome tab during upload**: Running another `browser-use` call while `clipper.py upload` runs attaches to the same tab and breaks the flow.
5. **Parakeet subprocess isolation**: Always call `parakeet.dll` via `pipeline/transcribe_worker.py`. On Windows, `DLL_PROCESS_DETACH` can abort with exit code `3221226505` (`0xC0000409`) *after* JSON output is flushed; `pipeline/transcribe.py` guards strictly for that exact teardown case.
6. **Score arithmetic**: Never trust a model-supplied total score. `pipeline/highlights.py` clamps each criterion (`hook_strength 0-30`, `payoff_retention 0-25`, `standalone_clarity 0-20`, `emotion_shareability 0-15`, `pacing_tightness 0-10`) and recomputes the `0-100` sum before filtering by `MIN_HIGHLIGHT_SCORE..MAX_HIGHLIGHT_SCORE`.
7. **9:16 safe zones (`1080x1920`)**: Top red area `0..288 px`, bottom red area `1248..1920 px`, right icon column `875..1080 px`. Keep hook text inside `y = 300..528`, 16:9 frame at `y = 546..1154`, and 3-word captions above `y = 1248`.
8. **Windows FFmpeg + emojis**: Do not render hook emojis through `libass` (drops/monochromes color emoji tables on Windows). Keep hook overlays in Pillow + Twemoji PNG cache and plain 3-word captions in `libass` with static Inter TTFs (`assets/fonts/`).
9. **Instagram captions**: Strip blank lines (single newlines only) and dispatch `input` + `change` + `blur` so React commits the caption (`n/2,200` counter > 0).
10. **YouTube Shorts**: `pipeline/platforms/youtube.py` DOM selectors are unverified against a live session; run `--platform youtube --dry-run --limit 1` first.

## After Any Code Change

1. Run `python clipper.py doctor` and confirm `0` failures.
2. Parse-check all Python files and platform templates (`ast.parse`).
3. Keep `memory/status.md` fresh with `python clipper.py status` (and rebuild `graphify-out/` if module structure changed).
4. For rendering changes, extract a frame with `ffmpeg -frames:v 1` and verify safe-zone alignment and Twemoji color visually.
5. Keep code comments short (1-2 lines, sentence case) explaining only non-obvious constraints.
