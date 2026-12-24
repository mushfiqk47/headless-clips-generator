"""Headless CLI for Clip Genaretor: doctor | run | score | upload | status."""

from pathlib import Path
import argparse
import hashlib
import importlib.util
import json
import re
import shutil
import sys
import time

from pipeline.config import load_config
from pipeline.facecam import detect_facecam_box
from pipeline.ffmpeg_tools import pick_encoder, probe_media
from pipeline.highlights import save_highlights, score_highlights
from pipeline.ingest import ensure_chunks, fetch_url, list_input_videos, load_local
from pipeline.memory import MemoryStore
from pipeline.platforms import instagram, tiktok, youtube
from pipeline.render import render_clip
from pipeline.transcribe import transcribe_media
from pipeline.upload_runner import run_platform_upload

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ADAPTERS = {
    "tiktok": tiktok.build_script,
    "instagram": instagram.build_script,
    "youtube": youtube.build_script,
}


def _safe_filename(title: str, max_len: int = 80) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "", title).strip().rstrip(".")
    return cleaned[:max_len].strip() or "clip"


def _clip_id(source_id: str, chunk_stem: str, start: float, end: float) -> str:
    raw = f"{source_id}:{chunk_stem}:{start:.2f}-{end:.2f}"
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:10]


def run_doctor(cfg) -> int:
    checks: list[tuple[str, bool, str]] = []
    for tool in ("ffmpeg", "ffprobe", "yt-dlp", "node", "browser-use"):
        found = shutil.which(tool)
        checks.append((f"tool:{tool}", bool(found), found or "missing on PATH"))
    for pkg in ("curl_cffi", "PIL", "cv2", "numpy", "openai", "dotenv", "yt_dlp"):
        ok = bool(importlib.util.find_spec(pkg))
        checks.append((f"py:{pkg}", ok, "installed" if ok else "missing"))
    try:
        enc = pick_encoder(cfg.video_encoder)
        checks.append(("encoder", True, enc))
    except Exception as ex:
        checks.append(("encoder", False, str(ex)))
    for label, path in (
        ("parakeet_dll", cfg.parakeet_dir / "parakeet.dll"),
        ("asr_model", cfg.asr_model_path),
        ("vad_model", cfg.vad_model_path),
        ("prompt_file", cfg.highlight_prompt_file),
        ("font_bold", cfg.fonts_dir / "Inter-Bold.ttf"),
        ("font_extrabold", cfg.fonts_dir / "Inter-ExtraBold.ttf"),
    ):
        checks.append((label, path.exists(), str(path)))
    checks.append(("llm_api_key", bool(cfg.llm_api_key), "set" if cfg.llm_api_key else "empty in .env"))
    checks.append((
        "score_range",
        0 <= cfg.min_highlight_score <= cfg.max_highlight_score <= 100,
        f"{cfg.min_highlight_score}..{cfg.max_highlight_score}",
    ))
    checks.append(("facecam_detect", True, f"{'ON' if cfg.facecam_detect else 'OFF'} (default off)"))

    failed = 0
    for name, ok, detail in checks:
        tag = "OK  " if ok else "FAIL"
        if not ok:
            failed += 1
        print(f"[{tag}] {name}: {detail}")
    return 1 if failed else 0


def _score_chunk(
    cfg,
    mem: MemoryStore,
    chunk_sid: str,
    transcript: dict,
    chunk_dur: float,
    args,
) -> tuple[list[dict], Path]:
    hl_path = cfg.transcripts_dir / f"{chunk_sid}_highlights.json"
    force = getattr(args, "force_score", False) or getattr(args, "force", False)
    if hl_path.exists() and hl_path.stat().st_size > 0 and not force:
        return json.loads(hl_path.read_text(encoding="utf-8")).get("clips", []), hl_path

    lo_score = args.min_score if args.min_score is not None else cfg.min_highlight_score
    hi_score = args.max_score if args.max_score is not None else cfg.max_highlight_score
    lo_sec = args.min_sec if args.min_sec is not None else cfg.min_clip_seconds
    hi_sec = args.max_sec if args.max_sec is not None else cfg.max_clip_seconds
    t0 = time.monotonic()
    print(f"[score] {chunk_sid} model={cfg.llm_model} score={lo_score}..{hi_score} dur={lo_sec}..{hi_sec}s")
    clips, stats = score_highlights(
        cfg, transcript, chunk_dur,
        max_clips=args.max_clips,
        min_score=lo_score, max_score=hi_score,
        min_sec=lo_sec, max_sec=hi_sec,
    )
    save_highlights(hl_path, clips, stats=stats, score_range=(lo_score, hi_score))
    mem.log_run(
        "score", chunk_sid,
        f"{cfg.llm_model} kept={stats['kept']}/{stats['proposed']} ({lo_score}-{hi_score})",
        time.monotonic() - t0, "OK",
        f"drop_dur={stats['dropped_duration']} drop_score={stats['dropped_score']}",
    )
    return clips, hl_path


def _process_source(cfg, mem: MemoryStore, src_meta: dict, args) -> list[Path]:
    sid = src_meta["source_id"]
    src_path = Path(src_meta["path"])
    mem.upsert_source({**src_meta, "path": str(src_path), "status": "READY"})

    t0 = time.monotonic()
    chunks = ensure_chunks(cfg, src_path, reencode=args.reencode_split)
    mem.upsert_source({**src_meta, "path": str(src_path), "chunks": len(chunks), "status": "SPLIT"})
    mem.log_run("split", sid, f"{len(chunks)} chunk(s)", time.monotonic() - t0, "OK")

    encoder = pick_encoder(cfg.video_encoder)
    rendered_paths: list[Path] = []
    existing_clips = {r["clip_id"]: r for r in mem.list_clips()}

    for idx, chunk in enumerate(chunks, start=1):
        chunk_sid = sid if len(chunks) == 1 else f"{sid}_p{idx:03d}"
        t1 = time.monotonic()
        print(f"[transcribe] {chunk.name}")
        transcript = transcribe_media(cfg, chunk_sid, chunk)
        mem.log_run("transcribe", chunk_sid, f"{len(transcript['words'])} words", time.monotonic() - t1, "OK")

        chunk_dur = probe_media(chunk)["duration"]
        clips, _ = _score_chunk(cfg, mem, chunk_sid, transcript, chunk_dur, args)

        if cfg.facecam_detect:
            box = detect_facecam_box(cfg, chunk)
            print(f"[facecam] detected={box}")

        for clip in clips:
            cid = _clip_id(sid, chunk.stem, clip["start"], clip["end"])
            out_mp4 = cfg.clips_dir / (_safe_filename(clip["title"]) + ".mp4")
            if (
                not args.force_render
                and cid in existing_clips
                and existing_clips[cid]["status"] == "RENDERED"
                and out_mp4.exists()
            ):
                print(f"[render] skip cached {out_mp4.name}")
                rendered_paths.append(out_mp4)
                continue
            if out_mp4.exists() and out_mp4.stat().st_size > 0 and not args.force_render:
                out_mp4 = cfg.clips_dir / f"{_safe_filename(clip['title'], 68)}_{cid[:5]}.mp4"

            t3 = time.monotonic()
            print(f"[render] {out_mp4.name} ({clip['start']:.1f}-{clip['end']:.1f}s score={clip['score']}/100) enc={encoder}")
            res = render_clip(cfg, chunk, transcript["words"], clip, out_mp4, encoder=encoder)
            hook_summary = " / ".join(x for x in (clip.get("hook_line1"), clip.get("hook_line2"), clip.get("hook_accent")) if x)
            tags = " ".join(clip.get("hashtags", []))
            score_label = f"{clip['score']}/100"
            if clip.get("score_breakdown"):
                score_label += f" ({clip['score_breakdown']})"
            mem.upsert_clip({
                "clip_id": cid,
                "source_id": sid,
                "range": f"{clip['start']:.1f}-{clip['end']:.1f}s",
                "score": score_label,
                "status": "RENDERED",
                "hook": hook_summary,
                "output": str(out_mp4),
                "caption": f"{clip['title']} {tags}".strip(),
            })
            mem.log_run("render", cid, f"{encoder} {score_label}", time.monotonic() - t3, "OK", out_mp4.name)
            rendered_paths.append(res["path"])

    mem.upsert_source({**src_meta, "path": str(src_path), "chunks": len(chunks), "status": "DONE"})
    mem.refresh_status()
    return rendered_paths


def _add_score_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--max-clips", type=int, default=None)
    parser.add_argument("--min-score", type=int, default=None, help="Override MIN_HIGHLIGHT_SCORE (0-100)")
    parser.add_argument("--max-score", type=int, default=None, help="Override MAX_HIGHLIGHT_SCORE (0-100)")
    parser.add_argument("--min-sec", type=int, default=None, help="Override MIN_CLIP_SECONDS")
    parser.add_argument("--max-sec", type=int, default=None, help="Override MAX_CLIP_SECONDS")


def main() -> None:
    cfg = load_config()
    cfg.ensure_dirs()
    mem = MemoryStore(cfg)

    parser = argparse.ArgumentParser(description="Headless Clip Genaretor pipeline.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("doctor", help="Verify tools, Python packages, models, fonts, encoder, and .env.")

    p_run = sub.add_parser("run", help="Process URL(s), file(s), or VIDEO_INPUT_DIR.")
    p_run.add_argument("targets", nargs="*", help="URL(s) or local video path(s); empty = scan VIDEO_INPUT_DIR")
    _add_score_args(p_run)
    p_run.add_argument("--reencode-split", action="store_true")
    p_run.add_argument("--force-score", action="store_true")
    p_run.add_argument("--force-render", action="store_true")
    p_run.add_argument("--upload", action="store_true")
    p_run.add_argument("--live", action="store_true", help="Disable dry-run when --upload is set")

    p_score = sub.add_parser("score", help="Score a local video's cached transcript with the rubric.")
    p_score.add_argument("target", help="Local video path")
    _add_score_args(p_score)
    p_score.add_argument("--force", action="store_true")

    p_up = sub.add_parser("upload", help="Upload rendered MP4s from CLIPS_DIR.")
    p_up.add_argument("--platform", default="", help="Comma-separated: tiktok,instagram,youtube")
    p_up.add_argument("--limit", type=int, default=0)
    mode = p_up.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--live", action="store_true")

    sub.add_parser("status", help="Refresh and print memory/status.md.")

    args = parser.parse_args()

    if args.cmd == "doctor":
        raise SystemExit(run_doctor(cfg))

    if args.cmd == "status":
        print(mem.refresh_status().read_text(encoding="utf-8"))
        return

    if args.cmd == "score":
        meta = load_local(Path(args.target))
        transcript = transcribe_media(cfg, meta["source_id"], Path(meta["path"]))
        clips, hl_path = _score_chunk(cfg, mem, meta["source_id"], transcript, meta["duration_s"], args)
        mem.refresh_status()
        print(f"SCORED: {len(clips)} clip(s) -> {hl_path}")
        for c in clips:
            print(f"  - [{c['score']}/100 {c.get('score_breakdown','')}] {c['start']:.1f}-{c['end']:.1f}s | {c['title']}")
        return

    if args.cmd == "upload":
        platforms = [p.strip().lower() for p in args.platform.split(",") if p.strip()] or list(cfg.upload_platforms)
        dry_override = True if args.dry_run else (False if args.live else None)
        for plat in platforms:
            if plat not in ADAPTERS:
                raise SystemExit(f"Unknown platform: {plat}")
            run_platform_upload(cfg, mem, plat, ADAPTERS[plat], limit=args.limit, dry_run_override=dry_override)
        return

    targets = args.targets or [str(p) for p in list_input_videos(cfg)]
    if not targets:
        print(f"No videos found in {cfg.video_input_dir}.")
        return

    all_rendered: list[Path] = []
    for t in targets:
        if t.startswith(("http://", "https://")):
            t0 = time.monotonic()
            print(f"[fetch] {t}")
            meta = fetch_url(cfg, t)
            mem.log_run("fetch", meta["source_id"], meta["platform"], time.monotonic() - t0, "OK", meta["title"])
        else:
            meta = load_local(Path(t))
        all_rendered.extend(_process_source(cfg, mem, meta, args))

    print(f"DONE: {len(all_rendered)} clip(s) ready in {cfg.clips_dir}")
    if args.upload:
        dry_override = False if args.live else True
        for plat in cfg.upload_platforms:
            if plat in ADAPTERS:
                run_platform_upload(cfg, mem, plat, ADAPTERS[plat], dry_run_override=dry_override)


if __name__ == "__main__":
    main()
