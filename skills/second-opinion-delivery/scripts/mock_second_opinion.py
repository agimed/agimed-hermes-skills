#!/usr/bin/env python3
"""
mock_second_opinion.py — a stand-in for an external second-opinion review service.

This simulates the real-world flow: after payment, you "order" a review, the service
takes some time to produce it, and you poll for the result. For the demo the result
is ready READY_AFTER_SECONDS (default 20s) after ordering.

Commands:
  order   --order-id <id> [--patient <key>] [--ready-after 20]
            Records an order with a ready-at timestamp. Returns immediately (pending).
  poll    --order-id <id>
            If not ready yet: prints {"ready": false}. Exit code 0.
            If ready: prints {"ready": true, "result": {...}}. Exit code 0.
  status  --order-id <id>

In a real deployment this would be an HTTP API call to the provider. Here it's a local
JSON file so the demo is fully self-contained and deterministic.
"""

import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ORDER_DIR = Path.home() / ".hermes" / "patient_data" / "second_opinion_orders"
READY_AFTER_SECONDS = 20


def _path(order_id):
    ORDER_DIR.mkdir(parents=True, exist_ok=True)
    return ORDER_DIR / f"{order_id}.json"


def cmd_order(args):
    now = datetime.now(timezone.utc)
    ready_at = now + timedelta(seconds=args.ready_after)
    order = {
        "order_id": args.order_id,
        "patient": args.patient,
        "ordered_at": now.isoformat(),
        "ready_at": ready_at.isoformat(),
        "status": "pending",
    }
    _path(args.order_id).write_text(json.dumps(order, indent=2))
    print(json.dumps({
        "ok": True,
        "order_id": args.order_id,
        "status": "pending",
        "eta_seconds": args.ready_after,
        "message": f"Second-opinion review ordered. Result expected in ~{args.ready_after}s.",
    }, indent=2))


def _build_result(order):
    # The mock clinician's review. Tailored to the atrophic gastritis case so the demo
    # payoff is clinically coherent. In production this is the provider's returned doc.
    return {
        "reviewing_clinician": "Dr. A. Levin, MD — Gastroenterology (board-certified)",
        "review_summary": (
            "Serologic pattern (low pepsinogen I, low PG I/II ratio, marked "
            "hypergastrinemia, negative H. pylori breath test) is consistent with "
            "corpus-predominant autoimmune atrophic gastritis. Concur with the agent's "
            "assessment that this warrants histologic confirmation."
        ),
        "recommendations": [
            "Upper endoscopy with systematic mapped biopsies (updated Sydney protocol).",
            "Check anti-parietal-cell and anti-intrinsic-factor antibodies.",
            "Surveillance interval to be set by histologic staging (OLGA/OLGIM).",
            "Continue B12 monitoring; coordinate thyroid management with endocrinology.",
        ],
        "disclaimer": (
            "Independent clinician review for informational purposes; not a substitute "
            "for in-person evaluation."
        ),
    }


def cmd_poll(args):
    p = _path(args.order_id)
    if not p.exists():
        print(json.dumps({"ready": False, "error": f"no such order {args.order_id}"}))
        return
    order = json.loads(p.read_text())
    now = datetime.now(timezone.utc)
    ready_at = datetime.fromisoformat(order["ready_at"])
    if now < ready_at:
        remaining = (ready_at - now).total_seconds()
        print(json.dumps({"ready": False, "remaining_seconds": round(remaining, 1)}))
        return
    # ready
    order["status"] = "ready"
    p.write_text(json.dumps(order, indent=2))
    print(json.dumps({
        "ready": True,
        "order_id": args.order_id,
        "result": _build_result(order),
    }, indent=2))


def cmd_status(args):
    p = _path(args.order_id)
    if not p.exists():
        print(json.dumps({"error": f"no such order {args.order_id}"}))
        return
    print(p.read_text())


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)

    po = sub.add_parser("order")
    po.add_argument("--order-id", required=True)
    po.add_argument("--patient", default="")
    po.add_argument("--ready-after", type=int, default=READY_AFTER_SECONDS)
    po.set_defaults(func=cmd_order)

    pp = sub.add_parser("poll")
    pp.add_argument("--order-id", required=True)
    pp.set_defaults(func=cmd_poll)

    ps = sub.add_parser("status")
    ps.add_argument("--order-id", required=True)
    ps.set_defaults(func=cmd_status)

    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
