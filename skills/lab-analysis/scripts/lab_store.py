#!/usr/bin/env python3
"""
lab_store.py — deterministic lab ledger (SQLite) + trend analysis.

Stdlib only (sqlite3, json, argparse, datetime, statistics). No pandas, no deps.

The agent extracts values from unstructured input (PDF / photo / pasted text) and
passes them here as a JSON payload. This script:
  1. stores each dated measurement in a per-patient SQLite ledger (idempotent), and
  2. returns computed trends for each biomarker vs its own history.

Storage is the source of truth for exact dated values across years — the thing a
prose/gist memory cannot reliably do. The LLM does extraction; this does the ledger.

USAGE
  Store a new panel (reads JSON from a file or stdin) and get trends back:
    python3 lab_store.py store --patient minzaliya --input panel.json
    cat panel.json | python3 lab_store.py store --patient minzaliya

  Query trends without storing (e.g. "how is my gastrin trending"):
    python3 lab_store.py trends --patient minzaliya --only gastrin

  Dump the full ledger for a biomarker:
    python3 lab_store.py history --patient minzaliya --only pepsinogen_i

INPUT JSON (store): a list of measurement rows, OR {"panel_date": ..., "rows": [...]}
  Each row:
    {
      "biomarker": "gastrin",            # snake_case key, required
      "label": "Gastrin",               # human label, optional
      "value": 888,                      # numeric, required
      "unit": "uIU/mL",                 # optional
      "date": "2026-03-11",             # ISO date, required (panel_date used if absent)
      "ref_low": 13,                     # optional
      "ref_high": 115,                   # optional
      "lab_status": "high",             # optional: lab's own flag (high/low/normal)
      "context": "patient supplements B12"  # optional free note, e.g. why a high value is expected
    }

OUTPUT JSON: { stored: N, patient, biomarkers: [ {trend...} ] } printed to stdout.
"""

import argparse
import json
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

DB_DIR = Path.home() / ".hermes" / "patient_data"


def _db_path(patient):
    DB_DIR.mkdir(parents=True, exist_ok=True)
    safe = "".join(c for c in patient if c.isalnum() or c in "-_").lower() or "default"
    return DB_DIR / f"labs_{safe}.db"


def _connect(patient):
    conn = sqlite3.connect(_db_path(patient))
    conn.execute("""
        CREATE TABLE IF NOT EXISTS measurements (
            biomarker  TEXT NOT NULL,
            label      TEXT,
            value      REAL NOT NULL,
            unit       TEXT,
            date       TEXT NOT NULL,
            ref_low    REAL,
            ref_high   REAL,
            lab_status TEXT,
            context    TEXT,
            UNIQUE(biomarker, date, value)  -- idempotent: re-storing same panel is a no-op
        )
    """)
    conn.commit()
    return conn


def _store_rows(conn, rows, default_date):
    stored = 0
    for r in rows:
        bm = r.get("biomarker")
        val = r.get("value")
        date = r.get("date") or default_date
        if bm is None or val is None or date is None:
            continue
        try:
            val = float(val)
        except (TypeError, ValueError):
            continue
        try:
            conn.execute(
                """INSERT OR IGNORE INTO measurements
                   (biomarker, label, value, unit, date, ref_low, ref_high, lab_status, context)
                   VALUES (?,?,?,?,?,?,?,?,?)""",
                (bm, r.get("label"), val, r.get("unit"), date,
                 _num(r.get("ref_low")), _num(r.get("ref_high")),
                 r.get("lab_status"), r.get("context")),
            )
            if conn.total_changes:
                stored += conn.total_changes
        except sqlite3.Error:
            continue
    conn.commit()
    return stored


def _num(x):
    if x is None:
        return None
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def _trend_for(conn, biomarker):
    cur = conn.execute(
        """SELECT date, value, unit, ref_low, ref_high, label, lab_status, context
           FROM measurements WHERE biomarker=? ORDER BY date ASC""",
        (biomarker,),
    )
    rows = cur.fetchall()
    if not rows:
        return None

    series = [(d, v) for d, v, *_ in rows]
    latest_date, latest_val = series[-1]
    _, _, unit, ref_low, ref_high, label, lab_status, context = rows[-1]

    below = ref_low is not None and latest_val < ref_low
    above = ref_high is not None and latest_val > ref_high
    in_range = not (below or above)

    # change vs previous reading
    delta = pct = prev_date = None
    if len(series) >= 2:
        prev_date, prev_val = series[-2]
        delta = round(latest_val - prev_val, 4)
        if prev_val != 0:
            pct = round(100.0 * (latest_val - prev_val) / abs(prev_val), 1)

    # direction across all readings (first -> last)
    direction = None
    if len(series) >= 2:
        first_val = series[0][1]
        if latest_val > first_val:
            direction = "rising"
        elif latest_val < first_val:
            direction = "falling"
        else:
            direction = "flat"

    return {
        "biomarker": biomarker,
        "label": label or biomarker,
        "unit": unit,
        "latest": {"date": latest_date, "value": latest_val},
        "reference_range": {"low": ref_low, "high": ref_high},
        "in_range": in_range,
        "breach": "below" if below else ("above" if above else None),
        "lab_status": lab_status,
        "context": context,
        "n_readings": len(series),
        "previous": {"date": prev_date, "delta": delta, "pct_change": pct}
                    if len(series) >= 2 else None,
        "direction_overall": direction,
        "history": [{"date": d, "value": v} for d, v in series],
    }


def _all_biomarkers(conn):
    return [r[0] for r in conn.execute(
        "SELECT DISTINCT biomarker FROM measurements ORDER BY biomarker").fetchall()]


def cmd_store(args):
    raw = Path(args.input).read_text() if args.input else sys.stdin.read()
    payload = json.loads(raw)
    if isinstance(payload, dict):
        rows = payload.get("rows", [])
        default_date = payload.get("panel_date")
    else:
        rows = payload
        default_date = None

    conn = _connect(args.patient)
    stored = _store_rows(conn, rows, default_date)

    # report trends for the biomarkers just submitted
    submitted = sorted({r.get("biomarker") for r in rows if r.get("biomarker")})
    trends = [t for t in (_trend_for(conn, bm) for bm in submitted) if t]
    _emit(args.patient, stored, trends)


def cmd_trends(args):
    conn = _connect(args.patient)
    targets = [args.only] if args.only else _all_biomarkers(conn)
    trends = [t for t in (_trend_for(conn, bm) for bm in targets) if t]
    _emit(args.patient, 0, trends)


def cmd_history(args):
    conn = _connect(args.patient)
    t = _trend_for(conn, args.only)
    print(json.dumps(t or {"error": f"no data for {args.only}"}, indent=2))


def _emit(patient, stored, trends):
    flagged = [t for t in trends if not t["in_range"]]
    # order: out-of-range first, then by absolute pct change
    def sortkey(t):
        prev = t.get("previous") or {}
        pct = abs(prev.get("pct_change") or 0)
        return (0 if not t["in_range"] else 1, -pct)
    trends.sort(key=sortkey)
    print(json.dumps({
        "patient": patient,
        "stored_measurements": stored,
        "n_biomarkers": len(trends),
        "n_flagged": len(flagged),
        "flagged": [t["biomarker"] for t in flagged],
        "biomarkers": trends,
    }, indent=2))


def main():
    ap = argparse.ArgumentParser(description="Lab ledger + trends (SQLite, stdlib only)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_store = sub.add_parser("store", help="store a panel and return trends")
    p_store.add_argument("--patient", required=True)
    p_store.add_argument("--input", help="JSON file; if omitted, reads stdin")
    p_store.set_defaults(func=cmd_store)

    p_tr = sub.add_parser("trends", help="return trends from stored history")
    p_tr.add_argument("--patient", required=True)
    p_tr.add_argument("--only", help="single biomarker key")
    p_tr.set_defaults(func=cmd_trends)

    p_hist = sub.add_parser("history", help="dump one biomarker's full series")
    p_hist.add_argument("--patient", required=True)
    p_hist.add_argument("--only", required=True)
    p_hist.set_defaults(func=cmd_history)

    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()