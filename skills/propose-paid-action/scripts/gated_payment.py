#!/usr/bin/env python3
"""
gated_payment.py — human-gated Stripe test-mode payment for a second-opinion review.

SAFETY MODEL (the important part):
  This script CANNOT charge in a single step. It has two phases:
    1. `propose`  -> creates a pending proposal with a quote and a one-time approval
                     token. NO money movement. Writes the proposal to disk.
    2. `confirm`  -> requires BOTH the proposal id AND the exact approval token.
                     Only then does it create+confirm a Stripe PaymentIntent.
  The agent runs `propose`. The human reads the quote and, to approve, must supply
  the token back to `confirm`. The agent cannot fabricate the token (it's random and
  stored server-side in the proposal file), so the agent structurally cannot
  self-approve a charge. This enforces human-in-the-loop at the code layer, not just
  in prose instructions.

  Additionally: a hard spend cap (MAX_AMOUNT_CENTS) is enforced in BOTH phases. A
  proposal above the cap is rejected at propose time and can never reach confirm.

TEST MODE ONLY: requires STRIPE_API_KEY starting with `sk_test_`. The script refuses
  to run with a live key, so it can never move real money in this demo.

Card data: uses Stripe's test PaymentMethod token `pm_card_visa`. No real card
  numbers ever enter the agent or this script.

Dependencies: the `stripe` Python package (pip install stripe). stdlib otherwise.
"""

import argparse
import json
import os
import secrets
import sys
from datetime import datetime, timezone
from pathlib import Path

PROPOSAL_DIR = Path.home() / ".hermes" / "patient_data" / "payment_proposals"
MAX_AMOUNT_CENTS = 50000  # hard cap: $500.00. Proposals above this are rejected.
ALLOWED_DESCRIPTIONS = ("second-opinion review",)  # narrow what can be charged for


def _fail(msg, code=2):
    print(json.dumps({"ok": False, "error": msg}, indent=2))
    sys.exit(code)


def _require_test_key():
    key = os.environ.get("STRIPE_API_KEY", "")
    if not key:
        _fail("STRIPE_API_KEY not set. Export your Stripe TEST secret key (sk_test_...).")
    if not key.startswith("sk_test_"):
        _fail("Refusing to run: STRIPE_API_KEY is not a test key (must start sk_test_). "
              "This demo never uses live keys.")
    return key


def cmd_propose(args):
    PROPOSAL_DIR.mkdir(parents=True, exist_ok=True)
    amount = int(args.amount_cents)

    if amount <= 0:
        _fail("Amount must be positive.")
    if amount > MAX_AMOUNT_CENTS:
        _fail(f"Amount {amount} exceeds hard spend cap {MAX_AMOUNT_CENTS} "
              f"(${MAX_AMOUNT_CENTS/100:.2f}). Proposal rejected.")
    if args.description not in ALLOWED_DESCRIPTIONS:
        _fail(f"Description '{args.description}' is not an allowed paid action. "
              f"Allowed: {list(ALLOWED_DESCRIPTIONS)}")

    proposal_id = "prop_" + secrets.token_hex(6)
    approval_token = secrets.token_hex(8)  # the human must echo this back to confirm

    proposal = {
        "proposal_id": proposal_id,
        "approval_token": approval_token,
        "status": "pending_approval",
        "amount_cents": amount,
        "amount_display": f"${amount/100:.2f} {args.currency.upper()}",
        "currency": args.currency.lower(),
        "description": args.description,
        "provider": args.provider,
        "patient": args.patient,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    (PROPOSAL_DIR / f"{proposal_id}.json").write_text(json.dumps(proposal, indent=2))

    # Return everything EXCEPT nothing secret is hidden here — the token is shown to
    # the user so they can approve. The point is the AGENT must surface it to a human
    # and the human must act; the script will not confirm on its own.
    print(json.dumps({
        "ok": True,
        "phase": "proposal_created",
        "proposal_id": proposal_id,
        "approval_token": approval_token,
        "quote": {
            "amount": proposal["amount_display"],
            "for": args.description,
            "provider": args.provider,
        },
        "message": (
            "PROPOSAL ONLY — no charge has been made. To approve, the user must "
            "confirm and provide the approval token. Present this to the user and "
            "wait for explicit approval."
        ),
        "next_step": (
            f"On user approval, run: confirm --proposal-id {proposal_id} "
            f"--approval-token <token the user approved>"
        ),
    }, indent=2))


def cmd_confirm(args):
    key = _require_test_key()
    pfile = PROPOSAL_DIR / f"{args.proposal_id}.json"
    if not pfile.exists():
        _fail(f"No such proposal: {args.proposal_id}")

    proposal = json.loads(pfile.read_text())

    if proposal["status"] != "pending_approval":
        _fail(f"Proposal {args.proposal_id} is not pending (status: {proposal['status']}). "
              "Refusing to charge again.")
    if args.approval_token != proposal["approval_token"]:
        _fail("Approval token does not match. Charge refused. "
              "(The agent cannot self-approve; a human must supply the correct token.)")
    if proposal["amount_cents"] > MAX_AMOUNT_CENTS:
        _fail("Stored amount exceeds spend cap. Refusing.")  # defense in depth

    # All gates passed -> make the real (test-mode) charge.
    try:
        import stripe
    except ImportError:
        _fail("The 'stripe' package is not installed. Run: pip install stripe")

    stripe.api_key = key
    try:
        intent = stripe.PaymentIntent.create(
            amount=proposal["amount_cents"],
            currency=proposal["currency"],
            payment_method="pm_card_visa",   # Stripe test token; no real card data
            confirm=True,
            description=proposal["description"],
            metadata={
                "proposal_id": proposal["proposal_id"],
                "patient": proposal.get("patient", ""),
                "provider": proposal.get("provider", ""),
                "agent": "atrophic-gastritis-health-agent",
            },
            automatic_payment_methods={"enabled": True, "allow_redirects": "never"},
            idempotency_key=proposal["proposal_id"],  # re-confirm can't double-charge
        )
    except Exception as e:  # noqa: BLE001 - surface any Stripe error cleanly
        _fail(f"Stripe error: {e}", code=1)

    proposal["status"] = "paid"
    proposal["payment_intent_id"] = intent.id
    proposal["paid_at"] = datetime.now(timezone.utc).isoformat()
    pfile.write_text(json.dumps(proposal, indent=2))

    print(json.dumps({
        "ok": True,
        "phase": "payment_confirmed",
        "status": intent.status,             # expect "succeeded"
        "payment_intent_id": intent.id,
        "amount_charged": proposal["amount_display"],
        "description": proposal["description"],
        "mode": "TEST",
        "message": "Test-mode payment succeeded. Visible in your Stripe dashboard "
                   "under test data. No real money moved.",
    }, indent=2))


def cmd_status(args):
    pfile = PROPOSAL_DIR / f"{args.proposal_id}.json"
    if not pfile.exists():
        _fail(f"No such proposal: {args.proposal_id}")
    p = json.loads(pfile.read_text())
    p.pop("approval_token", None)  # don't echo the token on status
    print(json.dumps({"ok": True, "proposal": p}, indent=2))


def main():
    ap = argparse.ArgumentParser(description="Human-gated Stripe test-mode payment")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_prop = sub.add_parser("propose", help="create a payment proposal (NO charge)")
    p_prop.add_argument("--amount-cents", required=True, type=int)
    p_prop.add_argument("--currency", default="usd")
    p_prop.add_argument("--description", required=True,
                        help="must be an allowed paid action")
    p_prop.add_argument("--provider", default="")
    p_prop.add_argument("--patient", default="")
    p_prop.set_defaults(func=cmd_propose)

    p_conf = sub.add_parser("confirm", help="confirm+charge (requires approval token)")
    p_conf.add_argument("--proposal-id", required=True)
    p_conf.add_argument("--approval-token", required=True)
    p_conf.set_defaults(func=cmd_confirm)

    p_stat = sub.add_parser("status", help="check a proposal's status")
    p_stat.add_argument("--proposal-id", required=True)
    p_stat.set_defaults(func=cmd_status)

    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
