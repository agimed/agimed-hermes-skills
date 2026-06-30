---
name: lab-analysis
description: >
  Use EVERY time the user submits, uploads, shares, or pastes lab results, blood test
  results, a lab report, bloodwork, or any panel of medical test values — in any format
  (PDF, photo/image, screenshot, or pasted text). Triggers on "here are my labs",
  "I got my blood test back", "new results", "can you look at this lab report",
  "analyze these results", "uploaded my bloodwork". Extracts the values, stores them in
  the patient's structured longitudinal ledger, updates the durable gist memory, and
  reports trends. This is the entry point for all new lab data.
version: 1.0.0
author: your-handle
license: MIT
platforms: [macos, linux]
metadata:
  hermes:
    tags: [health, labs, biomarkers, storage, trends, atrophic-gastritis]
related_skills: [research-biomarker-literature]
---

# Lab analysis: extract, store, trend, and research

Run this whenever new lab results arrive in any format. It does three things in order:
extract + STORE the values deterministically, force-update the gist memory, then run
research on the significant findings. The numeric ledger is the source of truth for
exact dated values over time — never rely on prose memory for the numbers. This skill
informs; it never diagnoses or recommends treatment.

## Patient identity
Use a stable patient key for the ledger (default for this deployment: `minzaliya`).
Always pass the same `--patient` value so history accumulates in one ledger.

## Step 1 — Extract and STORE (deterministic ledger)
1. Read the submitted results from whatever format they arrived in (PDF, image, or
   text). Extract every test as a row. For each, capture: a snake_case `biomarker`
   key, a human `label`, the numeric `value`, `unit`, the `date` of THAT test (labs in
   one upload may have different draw dates — preserve each), `ref_low`/`ref_high` from
   the reference range, the lab's own `lab_status` (high/low/normal), and a `context`
   note where a value needs one (e.g. a high B12 that reflects supplementation).
2. Build a JSON payload: `{"panel_date": "<fallback date>", "rows": [ ...rows ]}`.
   Use per-row `date` whenever the report gives one; `panel_date` is only a fallback.
3. Write it to a temp file and store it:
   `python3 ${HERMES_SKILL_DIR}/scripts/lab_store.py store --patient minzaliya --input <tmp.json>`
4. The script returns JSON with `stored_measurements`, `flagged` biomarkers, and a
   `biomarkers` array of trends (latest value, range breach, change vs previous reading
   with %, overall direction, and full dated history). TRUST these numbers — they come
   from the stored ledger, not from your reading. Report values exactly as returned.
5. Before finalizing, show the user the extracted values you stored and ask them to
   confirm the extraction is correct (a quick human-in-the-loop check on OCR/parsing).

## Step 2 — Force-update the gist memory
Explicitly write a concise durable summary to memory (do not rely on automatic memory;
call the memory write directly). The gist should capture the clinical picture in prose:
the condition context, which biomarkers are abnormal and their direction, and any
important interpretive notes (e.g. "active B12 high but patient supplements"). Keep the
EXACT numbers and dates in the ledger (Step 1); the gist holds the narrative. Updating
both in parallel is the point: ledger = queryable numbers over time, gist = the story.

## Step 3 — Research the significant findings
For the flagged biomarkers (especially the most significant — here typically the
atrophic-gastritis triad of low pepsinogen I, low PG I/II ratio, high gastrin), hand
off to the `research-biomarker-literature` skill to pull current peer-reviewed evidence
via the pubmed MCP. Prefer recent sources. Do NOT diagnose; surface evidence.

## Reporting back
- Lead with the single most significant finding using the script's exact values.
- Note other flagged biomarkers briefly; contextualize benign-looking flags (e.g. high
  B12 from supplementation) so the user isn't alarmed unnecessarily.
- Where history exists, state the trend explicitly with dates (e.g. "TSH fell from
  14.21 on 2025-09-22 to 7.32 on 2026-02-27, down 48.5%, still above range").
- End with the research summary and the not-medical-advice line: this is research
  context to review with a licensed clinician, not a diagnosis.

## Pitfalls
- Do NOT skip Step 1 storage — storing the exact dated values is the core purpose.
- Do NOT report numbers from your own reading; use the script's returned values.
- Do NOT overwrite per-test dates with a single panel date when the report distinguishes them.
- Do NOT diagnose or stage disease; surface flags and evidence only.
- If extraction is uncertain, show what you parsed and ask before storing.

## Verification
Succeeded if: values were stored (stored_measurements > 0, or 0 on a confirmed
re-submission), the user confirmed the extraction, the gist memory was updated, trends
were reported with exact dated values from the ledger, significant findings were
researched, and the not-medical-advice line was included.