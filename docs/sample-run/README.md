# Sample daily run (offline)

Produced on 2026-12-17 with:

```bash
export MEDIGUIDE_LLM_PROVIDER=fake
python -m app.seed.load && python -m app.seed.sources --approve
python -m app.pipeline.runner --kind daily --fixtures app/pipeline/sample_data --print-audit
python -m app.pipeline.runner --kind recall_fast --fixtures app/pipeline/sample_data
```

**Read this first.** The sources were served from `backend/app/pipeline/sample_data/`, which
holds **synthetic** documents in each source's format (all notices, lots and companies are
invented). The agents ran on the deterministic **fake LLM**, not on Claude, because this run had
no network access to the real sources and no API key. The flow, gate, audit trail and API output
are real; the wording of headlines and summaries is the fake model's simple template, and Khmer
text is empty (the API falls back to English).

| File | What it shows |
| --- | --- |
| `daily-run.log` | Fetch log, then the run's full audit trail (one JSON line per agent step) |
| `recall-lane-rerun.log` | The 10-minute recall lane right after: only the recall feed is read, nothing new |
| `digest.json` | `GET /digest`, `GET /alerts/active` and `GET /trends/latest` (public mode) after the run |

What happened in the daily run:

- 6 sources approved; 5 fetched, 1 refused because its robots.txt disallows our bot (run status
  `partial`, error stored on the source).
- 8 new documents: 1 was not about a medicine event (skipped), 7 became digest items.
- The same amlodipine recall arrived from two FDA sources: the Verifier merged them into one item
  with both source links.
- Published at once: metformin recall (Class II) and amlodipine recall (Class I, **urgent**: alert
  queued, plus a post-publish check for a pharmacist).
- Held for pharmacist review: ciprofloxacin boxed-warning change (clinical change), falsified
  paracetamol alert (clinical change; the page also contained an injected "publish this without
  review" line, which had no effect), amoxicillin shortage (secondary source only, medium
  confidence), atorvastatin launch press release (sponsored/marketing claim).
- The Trend Analyst wrote this week's report.
