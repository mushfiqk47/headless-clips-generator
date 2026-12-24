from pathlib import Path
import json
import re

from openai import OpenAI

from pipeline.config import Config

RUBRIC_MAX = {
    "hook_strength": 30,
    "payoff_retention": 25,
    "standalone_clarity": 20,
    "emotion_shareability": 15,
    "pacing_tightness": 10,
}


def load_system_prompt(cfg: Config, min_sec: int, max_sec: int, min_score: int, max_score: int) -> str:
    text = cfg.highlight_prompt_file.read_text(encoding="utf-8")
    return (
        text.replace("MIN_CLIP_SECONDS", str(min_sec))
        .replace("MAX_CLIP_SECONDS", str(max_sec))
        .replace("MIN_HIGHLIGHT_SCORE", str(min_score))
        .replace("MAX_HIGHLIGHT_SCORE", str(max_score))
    )


def compute_rubric_score(item: dict) -> tuple[int, dict[str, int]]:
    """Compute the 0-100 total from clamped sub-scores so the LLM cannot inflate arithmetic."""
    raw = item.get("scores")
    if isinstance(raw, dict):
        breakdown: dict[str, int] = {}
        for key, cap in RUBRIC_MAX.items():
            try:
                val = int(round(float(raw.get(key, 0))))
            except (TypeError, ValueError):
                val = 0
            breakdown[key] = max(0, min(cap, val))
        return sum(breakdown.values()), breakdown

    # Fallback only if an older cached response or model omits the rubric breakdown.
    try:
        fallback = float(item.get("score", 0))
    except (TypeError, ValueError):
        return 0, {}
    total = int(round(fallback * 10 if 0 < fallback <= 10 else fallback))
    return max(0, min(100, total)), {}


def format_breakdown(breakdown: dict[str, int]) -> str:
    if not breakdown:
        return ""
    return (
        f"H{breakdown['hook_strength']}/"
        f"P{breakdown['payoff_retention']}/"
        f"C{breakdown['standalone_clarity']}/"
        f"E{breakdown['emotion_shareability']}/"
        f"T{breakdown['pacing_tightness']}"
    )


def group_segments(words: list[dict], segment_sec: float = 5.0) -> list[dict]:
    segs: list[dict] = []
    cur: list[dict] = []
    for w in words:
        if not cur:
            cur.append(w)
            continue
        gap = w["start"] - cur[-1]["end"]
        span = w["end"] - cur[0]["start"]
        if gap > 1.0 or span >= segment_sec:
            segs.append({
                "start": round(cur[0]["start"], 2),
                "end": round(cur[-1]["end"], 2),
                "text": " ".join(x["w"] for x in cur),
            })
            cur = [w]
        else:
            cur.append(w)
    if cur:
        segs.append({
            "start": round(cur[0]["start"], 2),
            "end": round(cur[-1]["end"], 2),
            "text": " ".join(x["w"] for x in cur),
        })
    return segs


def snap_to_words(words: list[dict], start: float, end: float, duration_s: float) -> tuple[float, float]:
    if not words:
        return round(max(0.0, start), 2), round(min(duration_s, end), 2)
    s_word = min(words, key=lambda w: abs(w["start"] - start))
    e_word = min(words, key=lambda w: abs(w["end"] - end))
    snapped_start = max(0.0, s_word["start"] - 0.12)
    snapped_end = min(duration_s, e_word["end"] + 0.30)
    if snapped_end <= snapped_start:
        return round(max(0.0, start), 2), round(min(duration_s, end), 2)
    return round(snapped_start, 2), round(snapped_end, 2)


def _extract_json(text: str) -> dict:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.S).strip()
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", cleaned, flags=re.S)
        if not m:
            raise
        return json.loads(m.group(0))


def _window_slices(segs: list[dict], window_sec: float = 480.0, overlap_sec: float = 30.0) -> list[list[dict]]:
    if not segs:
        return []
    total_end = segs[-1]["end"]
    if total_end <= window_sec:
        return [segs]
    windows: list[list[dict]] = []
    t = segs[0]["start"]
    while t < total_end:
        w = [s for s in segs if s["end"] >= t and s["start"] <= t + window_sec]
        if w:
            windows.append(w)
        t += window_sec - overlap_sec
    return windows


def _dedupe_overlaps(clips: list[dict], iou_limit: float = 0.35) -> list[dict]:
    kept: list[dict] = []
    for c in sorted(clips, key=lambda x: x["score"], reverse=True):
        if any(
            (max(c["end"], k["end"]) - min(c["start"], k["start"])) > 0
            and max(0.0, min(c["end"], k["end"]) - max(c["start"], k["start"]))
            / (max(c["end"], k["end"]) - min(c["start"], k["start"])) >= iou_limit
            for k in kept
        ):
            continue
        kept.append(c)
    return kept


def score_highlights(
    cfg: Config,
    transcript: dict,
    duration_s: float,
    max_clips: int | None = None,
    min_score: int | None = None,
    max_score: int | None = None,
    min_sec: int | None = None,
    max_sec: int | None = None,
) -> tuple[list[dict], dict]:
    if not cfg.llm_api_key:
        raise RuntimeError("LLM_API_KEY is empty in .env")
    lo_score = cfg.min_highlight_score if min_score is None else min_score
    hi_score = cfg.max_highlight_score if max_score is None else max_score
    lo_sec = cfg.min_clip_seconds if min_sec is None else min_sec
    hi_sec = cfg.max_clip_seconds if max_sec is None else max_sec
    if not (0 <= lo_score <= hi_score <= 100):
        raise ValueError(f"Score range must satisfy 0 <= min <= max <= 100 (got {lo_score}..{hi_score})")
    if not (0 < lo_sec <= hi_sec):
        raise ValueError(f"Duration range must satisfy 0 < min <= max (got {lo_sec}..{hi_sec})")

    words = transcript["words"]
    segs = group_segments(words)
    windows = _window_slices(segs)
    client = OpenAI(base_url=cfg.llm_base_url, api_key=cfg.llm_api_key, timeout=120.0)
    sys_prompt = load_system_prompt(cfg, lo_sec, hi_sec, lo_score, hi_score)

    stats = {"windows": len(windows), "proposed": 0, "dropped_duration": 0, "dropped_score": 0, "kept": 0}
    candidates: list[dict] = []
    limit = max_clips or cfg.max_clips_per_chunk

    for w_segs in windows:
        w_start, w_end = w_segs[0]["start"], w_segs[-1]["end"]
        body = "\n".join(f"[{s['start']:.1f}-{s['end']:.1f}] {s['text']}" for s in w_segs)
        user_prompt = (
            f"Window: {w_start:.1f}s to {w_end:.1f}s (total video {duration_s:.1f}s).\n"
            f"Return up to {limit} highest-scoring clips within {lo_sec}-{hi_sec}s "
            f"and target rubric score {lo_score}-{hi_score}/100.\n\n{body}"
        )
        resp = client.chat.completions.create(
            model=cfg.llm_model,
            messages=[
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.5,
        )
        parsed = _extract_json(resp.choices[0].message.content or "")
        for item in parsed.get("clips", []):
            stats["proposed"] += 1
            try:
                raw_start = max(0.0, float(item["start"]))
                raw_end = min(duration_s, float(item["end"]))
            except (KeyError, TypeError, ValueError):
                stats["dropped_duration"] += 1
                continue
            start, end = snap_to_words(words, raw_start, raw_end, duration_s)
            dur = end - start
            if dur < lo_sec or dur > hi_sec:
                stats["dropped_duration"] += 1
                continue
            score, breakdown = compute_rubric_score(item)
            if score < lo_score or score > hi_score:
                stats["dropped_score"] += 1
                continue
            candidates.append({
                "start": start,
                "end": end,
                "duration": round(dur, 2),
                "score": score,
                "scores": breakdown,
                "score_breakdown": format_breakdown(breakdown),
                "reason": str(item.get("reason", "")).strip(),
                "hook_line1": str(item.get("hook_line1", "")).strip(),
                "hook_line2": str(item.get("hook_line2", "")).strip(),
                "hook_accent": str(item.get("hook_accent", "")).strip(),
                "title": str(item.get("title", "")).strip() or "Highlight Clip",
                "hashtags": [str(h).strip() for h in item.get("hashtags", []) if str(h).strip()],
            })

    selected = _dedupe_overlaps(candidates)[:limit]
    stats["kept"] = len(selected)
    return selected, stats


def save_highlights(path: Path, clips: list[dict], stats: dict | None = None, score_range: tuple[int, int] | None = None) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload: dict = {"clips": clips}
    if score_range:
        payload["score_range"] = {"min": score_range[0], "max": score_range[1]}
    if stats:
        payload["stats"] = stats
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path
