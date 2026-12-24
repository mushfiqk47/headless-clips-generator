from datetime import date, datetime
from pathlib import Path
import re

from pipeline.config import Config

LEDGER_LINE = re.compile(r"^-\s+(.+?)\s+\((\d{4}-\d{2}-\d{2}[^)]*)\)\s+-\s+(.+)$")

SOURCE_COLS = ["source_id", "platform", "title", "duration_s", "status", "path", "chunks", "url", "updated"]
CLIP_COLS = ["clip_id", "source_id", "range", "score", "status", "hook", "output", "caption", "updated"]


def now_ts() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def norm_title(title: str) -> str:
    return re.sub(r"[\s_]+", " ", title).strip().lower()


def _cell(value: object) -> str:
    text = str(value if value is not None else "")
    return text.replace("|", "\\|").replace("\r", " ").replace("\n", " ").strip()


def _split_row(line: str) -> list[str]:
    # Split on unescaped pipes only so hook text containing \| survives round-trip.
    parts = re.split(r"(?<!\\)\|", line.strip().strip("|"))
    return [p.strip().replace("\\|", "|") for p in parts]


def _read_table(path: Path, cols: list[str]) -> list[dict[str, str]]:
    if not path.exists():
        return []
    rows: list[dict[str, str]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if not s.startswith("|") or s.startswith("|---") or s.startswith("| ---"):
            continue
        vals = _split_row(s)
        if vals == cols or len(vals) != len(cols):
            continue
        rows.append(dict(zip(cols, vals)))
    return rows


def _write_table(path: Path, heading: str, cols: list[str], rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        f"# {heading}",
        "",
        "| " + " | ".join(cols) + " |",
        "| " + " | ".join("---" for _ in cols) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(_cell(row.get(c, "")) for c in cols) + " |")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


class MemoryStore:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.sources_file = cfg.memory_dir / "sources.md"
        self.clips_file = cfg.memory_dir / "clips.md"
        self.runs_file = cfg.memory_dir / "runs.md"
        self.status_file = cfg.memory_dir / "status.md"
        cfg.memory_dir.mkdir(parents=True, exist_ok=True)

    def read_ledger_entries(self, platform: str) -> list[tuple[str, str, str]]:
        path = self.cfg.ledger_for(platform)
        if not path.exists():
            return []
        out: list[tuple[str, str, str]] = []
        for line in path.read_text(encoding="utf-8").splitlines():
            m = LEDGER_LINE.match(line.strip())
            if m:
                out.append((m[1], m[2], m[3].strip()))
        return out

    def load_posted(self, platform: str) -> set[str]:
        return {norm_title(t) for t, _, st in self.read_ledger_entries(platform) if st == "POSTED"}

    def load_blocked(self, platform: str) -> set[str]:
        # UNKNOWN may already be published; block auto-retry until checked manually.
        return {
            norm_title(t)
            for t, _, st in self.read_ledger_entries(platform)
            if st in {"POSTED", "UNKNOWN"}
        }

    def count_posted_today(self, platform: str) -> int:
        today = date.today().strftime("%Y-%m-%d")
        return sum(
            1
            for _, ts, st in self.read_ledger_entries(platform)
            if ts.startswith(today) and st == "POSTED"
        )

    def log_upload(self, platform: str, title: str, status: str) -> str:
        path = self.cfg.ledger_for(platform)
        path.parent.mkdir(parents=True, exist_ok=True)
        ts = now_ts()
        if not path.exists():
            path.write_text(f"# {platform.title()} Upload Log\n", encoding="utf-8")
        with path.open("a", encoding="utf-8") as f:
            f.write(f"- {title} ({ts}) - {status}\n")
        return ts

    def list_sources(self) -> list[dict[str, str]]:
        return _read_table(self.sources_file, SOURCE_COLS)

    def upsert_source(self, record: dict[str, object]) -> None:
        rows = self.list_sources()
        sid = str(record["source_id"])
        clean = {c: str(record.get(c, "")) for c in SOURCE_COLS}
        clean["updated"] = now_ts()
        for i, row in enumerate(rows):
            if row["source_id"] == sid:
                rows[i] = {**row, **{k: v for k, v in clean.items() if v != ""}}
                break
        else:
            rows.append(clean)
        _write_table(self.sources_file, "Sources", SOURCE_COLS, rows)

    def list_clips(self) -> list[dict[str, str]]:
        return _read_table(self.clips_file, CLIP_COLS)

    def upsert_clip(self, record: dict[str, object]) -> None:
        rows = self.list_clips()
        cid = str(record["clip_id"])
        clean = {c: str(record.get(c, "")) for c in CLIP_COLS}
        clean["updated"] = now_ts()
        for i, row in enumerate(rows):
            if row["clip_id"] == cid:
                rows[i] = {**row, **{k: v for k, v in clean.items() if v != ""}}
                break
        else:
            rows.append(clean)
        _write_table(self.clips_file, "Clips", CLIP_COLS, rows)

    def log_run(self, stage: str, target: str, detail: str, elapsed_s: float, status: str, note: str = "") -> None:
        if not self.runs_file.exists():
            self.runs_file.write_text("# Pipeline Run Log\n\n", encoding="utf-8")
        line = (
            f"- {now_ts()} | {_cell(stage)} | {_cell(target)} | "
            f"{_cell(detail)} | {elapsed_s:.1f}s | {_cell(status)} | {_cell(note)}\n"
        )
        with self.runs_file.open("a", encoding="utf-8") as f:
            f.write(line)

    def refresh_status(self) -> Path:
        sources = self.list_sources()
        clips = self.list_clips()
        mp4s = sorted(p for p in self.cfg.clips_dir.glob("*.mp4") if p.stat().st_size > 0) if self.cfg.clips_dir.exists() else []
        lines = [
            "# Pipeline Status",
            "",
            f"Updated: {now_ts()}",
            "",
            f"- Sources tracked: {len(sources)}",
            f"- Clips generated: {len(clips)}",
            f"- Ready MP4s in `clips/`: {len(mp4s)}",
            "",
            "## Uploads by Platform",
            "",
            "| platform | posted_total | posted_today | daily_limit | pending | ledger |",
            "| --- | --- | --- | --- | --- | --- |",
        ]
        for platform in ("tiktok", "instagram", "youtube"):
            posted = self.load_posted(platform)
            today_count = self.count_posted_today(platform)
            limit = self.cfg.daily_limit.get(platform, 15)
            pending = sum(1 for p in mp4s if norm_title(p.stem) not in posted)
            ledger = self.cfg.ledger_for(platform).name
            lines.append(f"| {platform} | {len(posted)} | {today_count} | {limit} | {pending} | `{ledger}` |")

        if self.runs_file.exists():
            recent = [l for l in self.runs_file.read_text(encoding="utf-8").splitlines() if l.startswith("- ")][-8:]
            if recent:
                lines += ["", "## Recent Runs", "", *recent]

        self.status_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return self.status_file
