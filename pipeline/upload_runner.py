from pathlib import Path
import base64
import json
import subprocess

from pipeline.config import Config
from pipeline.memory import MemoryStore, norm_title

COMMON_HELPERS = r'''
import base64, json, time

_orig_js = js

def clear_dialog():
    try:
        cdp("Page.handleJavaScriptDialog", accept=False)
        time.sleep(0.3)
    except Exception:
        pass

def js(expr):
    try:
        return _orig_js(expr)
    except Exception:
        clear_dialog()
        time.sleep(0.5)
        return _orig_js(expr)
'''


def _b64(text: str) -> str:
    return base64.b64encode(text.encode("utf-8")).decode("ascii")


def _read_description(cfg: Config) -> str:
    if not cfg.description_file.exists():
        return ""
    return cfg.description_file.read_text(encoding="utf-8").rstrip("\n")


def _format_caption(platform: str, title: str, description: str) -> str:
    if platform == "instagram":
        # Instagram's editor drops the first line if a caption contains blank lines.
        lines = [line for line in description.splitlines() if line.strip()]
        return title + ("\n" + "\n".join(lines) if lines else "")
    return title + ("\n\n" + description if description else "")


def run_platform_upload(
    cfg: Config,
    memory: MemoryStore,
    platform: str,
    build_script,
    limit: int = 0,
    dry_run_override: bool | None = None,
) -> list[tuple[str, str]]:
    if not cfg.clips_dir.exists():
        raise FileNotFoundError(f"CLIPS_DIR not found: {cfg.clips_dir}")

    dry_run = cfg.dry_run[platform] if dry_run_override is None else dry_run_override
    daily_limit = cfg.daily_limit[platform]
    sent_today = memory.count_posted_today(platform)
    if sent_today >= daily_limit and not dry_run:
        print(f"[{platform}] DAILY_LIMIT_REACHED: {sent_today}/{daily_limit}")
        return []

    videos = sorted(p for p in cfg.clips_dir.glob("*.mp4") if p.stat().st_size > 0)
    blocked = memory.load_blocked(platform)
    pending = [v for v in videos if norm_title(v.stem) not in blocked]
    if limit > 0:
        pending = pending[:limit]

    desc = _read_description(cfg)
    items = [
        {
            "title": v.stem,
            "path": str(v),
            "caption": _format_caption(platform, v.stem, desc),
        }
        for v in pending
    ]
    print(f"[{platform}] FOUND={len(videos)} BLOCKED={len(blocked)} PENDING={len(items)} TODAY={sent_today}/{daily_limit} DRY_RUN={dry_run}")
    if not items:
        return []

    budget = max(1, daily_limit - sent_today) if dry_run else max(0, daily_limit - sent_today)
    body = build_script(
        cfg=cfg,
        items_b64=_b64(json.dumps(items, ensure_ascii=False)),
        pacing=cfg.pacing[platform],
        dry_run=dry_run,
        budget=budget,
    )
    script = COMMON_HELPERS + "\n" + body

    proc = subprocess.Popen(
        ["browser-use"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1,
    )
    assert proc.stdin is not None and proc.stdout is not None
    proc.stdin.write(script)
    proc.stdin.close()

    results: list[tuple[str, str]] = []
    fatal = None
    for line in proc.stdout:
        line = line.rstrip("\n")
        print(line, flush=True)
        if line.startswith("FATAL:"):
            fatal = line
        elif line.startswith("RESULT|"):
            _, title, status = line.split("|", 2)
            status = status.strip()
            memory.log_upload(platform, title, status)
            results.append((title, status))

    proc.wait()
    if fatal:
        raise RuntimeError(fatal)
    if proc.returncode != 0:
        print(f"[{platform}] BROWSER_USE_EXIT={proc.returncode}")
    memory.refresh_status()
    return results
