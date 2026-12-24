# Graph Report - Clip Genaretor  (2026-12-24)

## Corpus Check
- Corpus is ~10,904 words - fits in a single context window. You may not need a graph.

## Summary
- 190 nodes · 512 edges · 12 communities (11 shown, 1 thin omitted)
- Extraction: 88% EXTRACTED · 11% INFERRED · 0% AMBIGUOUS · INFERRED: 58 edges (avg confidence: 0.89)
- Token cost: 0 input · 0 output

## Community Hubs (Navigation)
- CLI & Pipeline Orchestration
- Config, Memory & Upload Runner
- Config & Subprocess Workers
- 9:16 Hook & Caption Renderer
- Highlight Rubric & Safety Rules
- Highlight Scoring Engine
- Agent Rules & Safe Zones
- Browser Upload Flows
- README & Runtime Architecture
- Sources, Clips & Run Memory
- Upload Status & Ledgers

## God Nodes (most connected - your core abstractions)
1. `Config` - 34 edges
2. `MemoryStore` - 20 edges
3. `_process_source()` - 19 edges
4. `main()` - 16 edges
5. `run_platform_upload()` - 15 edges
6. `render_clip()` - 13 edges
7. `score_highlights()` - 12 edges
8. `probe_media()` - 11 edges
9. `fetch_url()` - 11 edges
10. `Weighted Scoring Rubric (0-100)` - 11 edges

## Surprising Connections (you probably didn't know these)
- `Clip 9c8a3598e0: The Leadership Vote Takes a Wild Turn` --conceptually_related_to--> `Weighted Scoring Rubric (0-100)`  [AMBIGUOUS]
  memory/clips.md → prompts/highlight_system.md
- `Scoring Model: cx/gpt-6-luna` --conceptually_related_to--> `Weighted Scoring Rubric (0-100)`  [INFERRED]
  memory/runs.md → prompts/highlight_system.md
- `_score_chunk()` --uses--> `MemoryStore`  [INFERRED]
  clipper.py → pipeline/memory.py
- `_process_source()` --uses--> `MemoryStore`  [INFERRED]
  clipper.py → pipeline/memory.py
- `YouTube Shorts Unverified Selectors Rule` --conceptually_related_to--> `YouTube Upload Status (0 posted, 2 pending)`  [INFERRED]
  AGENTS.md → memory/status.md

## Import Cycles
- None detected.

## Hyperedges (group relationships)
- **0-100 Highlight Scoring Rubric Criteria** — prompts_highlight_system_hook_strength, prompts_highlight_system_payoff_retention, prompts_highlight_system_standalone_clarity, prompts_highlight_system_emotion_shareability, prompts_highlight_system_pacing_tightness, prompts_highlight_system_weighted_rubric [EXTRACTED 1.00]
- **End-to-End Video-to-Clip Pipeline Flow** — readme_ingest_split, readme_local_asr, prompts_highlight_system_weighted_rubric, readme_rendering_pipeline, readme_upload_ledgers [INFERRED 0.85]
- **Safe Multi-Platform Upload Protocol** — agents_dry_run_invariant, agents_idempotency_invariant, agents_live_tab_isolation, agents_instagram_caption_rule, agents_youtube_unverified_rule [EXTRACTED 1.00]

## Communities (12 total, 1 thin omitted)

### Community 0 - "CLI & Pipeline Orchestration"
Cohesion: 0.13
Nodes (24): _add_score_args(), _clip_id(), main(), _process_source(), run_doctor(), _safe_filename(), _score_chunk(), extract_wav_16k() (+16 more)

### Community 1 - "Config, Memory & Upload Runner"
Cohesion: 0.14
Nodes (14): Config, _cell(), MemoryStore, norm_title(), now_ts(), _read_table(), _split_row(), _write_table() (+6 more)

### Community 2 - "Config & Subprocess Workers"
Cohesion: 0.15
Nodes (8): _get_bool(), _get_float(), _get_int(), _get_path(), load_config(), load_env(), detect_facecam_box(), main()

### Community 3 - "9:16 Hook & Caption Renderer"
Cohesion: 0.23
Nodes (14): video_encode_args(), _ass_escape(), _ass_time(), build_three_word_ass(), _fetch_twemoji(), _ff_escape(), _hex_to_ass_color(), layout_geometry() (+6 more)

### Community 4 - "Highlight Rubric & Safety Rules"
Cohesion: 0.18
Nodes (11): Clip Boundary Rules, emotion_shareability (0-15), hook_strength (0-30), Hook Text & Title Rules, Highlight JSON Output Schema, pacing_tightness (0-10), payoff_retention (0-25), standalone_clarity (0-20) (+3 more)

### Community 5 - "Highlight Scoring Engine"
Cohesion: 0.22
Nodes (10): compute_rubric_score(), _dedupe_overlaps(), _extract_json(), format_breakdown(), group_segments(), load_system_prompt(), save_highlights(), score_highlights() (+2 more)

### Community 6 - "Agent Rules & Safe Zones"
Cohesion: 0.31
Nodes (6): clipper.py CLI Entry Point, Graphify Knowledge Graph (graphify-out/), Pipeline Module Map, Post-Change Verification Checklist, 9:16 Safe Zones (1080x1920), Hardware-Fallback 9:16 Rendering

### Community 7 - "Browser Upload Flows"
Cohesion: 0.43
Nodes (4): browser-use / browser_harness Basics, Instagram Reels Upload Flow, Instagram Verification & Caption Repair Flow, TikTok Studio Upload Flow

### Community 8 - "README & Runtime Architecture"
Cohesion: 0.25
Nodes (5): xQc GTA 6 Stream Description Template, Repository Directory Layout, Ingest & 60-Minute Chunking, Local ASR (parakeet.cpp + Silero VAD), External & Python Dependencies

### Community 9 - "Sources, Clips & Run Memory"
Cohesion: 0.36
Nodes (5): Clip 9c8a3598e0: The Leadership Vote Takes a Wild Turn, Clip acae25abee: The Walmart Damage Debate, Run History: local_the-future-of-amp-kai-cenat-_bcc62c42, Scoring Model: cx/gpt-6-luna, Source: The Future Of AMP... - Kai Cenat Live

### Community 10 - "Upload Status & Ledgers"
Cohesion: 0.47
Nodes (4): Instagram Upload Status (66 posted, 2 pending), TikTok Upload Status (111 posted, 2 pending), YouTube Upload Status (0 posted, 2 pending), Append-Only Platform Upload Ledgers

## Ambiguous Edges - Review These
- `Weighted Scoring Rubric (0-100)` → `Clip 9c8a3598e0: The Leadership Vote Takes a Wild Turn`  [AMBIGUOUS]
  memory/clips.md · relation: conceptually_related_to

## Knowledge Gaps
- **5 isolated node(s):** `hook_strength (0-30)`, `payoff_retention (0-25)`, `standalone_clarity (0-20)`, `emotion_shareability (0-15)`, `pacing_tightness (0-10)`
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 24 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **1 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `Config` connect `Config, Memory & Upload Runner` to `CLI & Pipeline Orchestration`, `Config & Subprocess Workers`, `9:16 Hook & Caption Renderer`, `Highlight Scoring Engine`?**
  _High betweenness centrality (0.102) - this node is a cross-community bridge._
- **Are the 19 inferred relationships involving `Config` (e.g. with `detect_facecam_box()` and `load_system_prompt()`) actually correct?**
  _`Config` has 19 INFERRED edges - model-reasoned connections that need verification._
- **What connects `hook_strength (0-30)`, `payoff_retention (0-25)`, `standalone_clarity (0-20)` to the rest of the system?**
  _5 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `CLI & Pipeline Orchestration` be split into smaller, more focused modules?**
  _Cohesion score 0.12727272727272726 - nodes in this community are weakly interconnected._
- **Why does `MemoryStore` connect `Config, Memory & Upload Runner` to `CLI & Pipeline Orchestration`?**
  _High betweenness centrality (0.040) - this node is a cross-community bridge._
- **Are the 4 inferred relationships involving `MemoryStore` (e.g. with `_process_source()` and `_score_chunk()`) actually correct?**
  _`MemoryStore` has 4 INFERRED edges - model-reasoned connections that need verification._

### Low-confidence Hints
_AMBIGUOUS edges — the extractor was unsure. Verify before acting on these._

- **What is the exact relationship between `Weighted Scoring Rubric (0-100)` and `Clip 9c8a3598e0: The Leadership Vote Takes a Wild Turn`?**
  _Edge tagged AMBIGUOUS (relation: conceptually_related_to) - confidence is low._