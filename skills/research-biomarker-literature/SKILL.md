---
name: research-biomarker-literature
description: >
  Use when a lab biomarker or symptom has been flagged as abnormal, trending, or
  concerning and the patient or agent wants current research context. Triggers on
  requests like "what does the research say about my low B12", "find studies on this
  result", "is this biomarker change significant", "look up literature on pepsinogen
  ratio", "any recent papers on atrophic gastritis and ferritin", "pull the research",
  or right after the lab-trend-analysis step surfaces an anomaly. Searches PubMed via
  the pubmed MCP server for peer-reviewed evidence tied to a specific biomarker in the
  context of the patient's condition.
version: 1.0.0
author: your-handle
license: MIT
platforms: [macos, linux]
metadata:
  hermes:
    tags: [health, research, pubmed, biomarkers, atrophic-gastritis]
related_skills: [lab-trend-analysis]
---

# Research a flagged biomarker in the literature

Given a biomarker that the lab-trend-analysis step (or the user) has flagged, gather
current peer-reviewed evidence about what that finding means in the context of the
patient's known conditions, and present it in plain language with citations. This
skill informs; it never diagnoses or recommends treatment.

## When to use this
- A lab result or vital has just been flagged as out-of-range or trending abnormally.
- The user asks what current research says about a specific biomarker or result.
- The user asks whether a biomarker change is clinically significant.
- The user asks about confirmed atrophic/autoimmune gastritis management, surveillance,
  prevention of progression, OLGA/OLGIM staging, intestinal metaplasia, neuroendocrine
  hyperplasia, type I gastric NETs, or adjuncts such as Acetium/L-cysteine.
- The user says "pull the research" / "yes, look it up" right after a flagged finding.
- Use ONLY after the relevant value/pathology finding and the patient's condition are
  known. If the condition or exact biomarker/pathology feature is unclear, ask one
  clarifying question first.

## Inputs you need before searching
- The biomarker or pathology feature (e.g. "vitamin B12", "pepsinogen I/II ratio",
  "gastrin-17", "OLGA III", "incomplete intestinal metaplasia", "neuroendocrine
  hyperplasia", "type I gastric NET risk", "Acetium/L-cysteine"). Carry over the
  SPECIFIC finding — do not search generically.
- The direction/magnitude/stage of the finding (e.g. "low and trending down over 6
  months", "OLGA stage 3 grade 2", "focal incomplete intestinal metaplasia in fundus").
- The patient's relevant condition(s) from MEMORY.md or the current message (here often:
  autoimmune atrophic gastritis). If any of these is missing, retrieve it from context
  or ask — do not search blind.

## Reference files
- `references/autoimmune-atrophic-gastritis.md`: condensed notes from a session on
  confirmed autoimmune atrophic gastritis, OLGA III, intestinal metaplasia,
  neuroendocrine hyperplasia/type I gastric NET monitoring, and Acetium/L-cysteine.
  Read this before answering detailed AIG surveillance/prevention questions.

## Procedure
1. Construct a focused query combining the flagged biomarker and the condition, e.g.
   `vitamin B12 deficiency AND autoimmune atrophic gastritis`. Prefer specific terms
   over broad ones. Add `AND (review OR meta-analysis)` when an overview is wanted
   rather than primary studies.
2. Search using the `pubmed_search_articles` tool (from the `pubmed` MCP server) with
   that query, requesting the top 5 results. You may add a recent-date filter to favor
   newer evidence.
3. Prefer recent, higher-evidence sources: systematic reviews, meta-analyses, and
   guidelines over single case reports. Note each result's year.
4. For the 2-3 most relevant PMIDs, call `pubmed_fetch_articles` to retrieve full
   metadata and abstracts, and extract: the finding, the population/context, and how
   directly it applies to this patient.
5. Summarize in plain language: what the research suggests this biomarker change may
   indicate, how strong/consistent the evidence is, and what remains uncertain.
   Paraphrase abstracts — do not paste long quotations.
6. Cite each claim using `pubmed_format_citations` on the PMIDs you used, so the user
   and their clinician get clean, verifiable references (do not hand-assemble citations).
7. End with: this is research context, not medical advice, and should be reviewed
   with a licensed clinician. If the finding is significant, this is a natural point
   to offer the gated next action (e.g. propose ordering a second-opinion review),
   but do NOT take that action here — hand off to the action/approval step.

## Examples
Request: "My B12 came back low again — what does the research say?"
- Query: `vitamin B12 deficiency AND autoimmune atrophic gastritis AND (review OR meta-analysis)`
- Retrieve top reviews via `pubmed_search_articles`, fetch the best 2-3 with
  `pubmed_fetch_articles`, summarize the established link between the condition and
  B12 malabsorption, note monitoring context, cite via `pubmed_format_citations`,
  append the not-medical-advice line, then offer the gated next action.

## Pitfalls
- Do NOT search before you know the biomarker/pathology feature, its direction/stage,
  and the condition.
- Do NOT lose the specific flagged finding and search something generic.
- When pathology says e.g. "OLGA classification: Stage 3, Grade 2", do NOT collapse it
  to "OLGA 2"; stage and grade are different fields and stage drives surveillance risk.
- Do NOT present a single case report as if it were consensus — weight by evidence level.
- Do NOT paste large quoted passages from abstracts; paraphrase and cite.
- Do NOT diagnose, stage, or recommend treatment or dosing beyond research-context
  framing; distinguish guideline-standard care from optional adjuncts.
- For Acetium/L-cysteine, state what is and is not proven: plausible acetaldehyde-binding
  mechanism and limited human data, but no proof of cancer/NET prevention or metaplasia
  reversal and no replacement for endoscopic surveillance.
- Do NOT trigger any purchase or external action from inside this skill — hand off.

## Verification
The skill succeeded if: a PubMed query ran via `pubmed_search_articles`, 2-3 relevant
sources were fetched and summarized in plain language with citations from
`pubmed_format_citations`, evidence strength was characterized, and the response ended
with the not-medical-advice line and a clean handoff to the gated action step. If no
relevant results returned, say so plainly and suggest broadening the query rather than
inventing findings.
