---
name: propose-paid-action
description: >
  Use when, after analyzing labs and reviewing the research, a real-world paid action
  is warranted — specifically paying for a second-opinion review of the patient's case
  by a licensed practitioner. Triggers on "should I get a second opinion", "can you
  arrange a specialist review", "order the second opinion", or as the offered next step
  after the lab-analysis and research steps surface a significant finding. This skill
  PROPOSES the payment and requires explicit human approval before any charge. It never
  charges autonomously.
version: 1.0.0
author: your-handle
license: MIT
platforms: [macos, linux]
metadata:
  hermes:
    tags: [payment, stripe, second-opinion, human-in-the-loop, health]
related_skills: [lab-analysis, research-biomarker-literature]
---

# Propose and (on approval) pay for a second-opinion review

This skill arranges payment for a licensed-practitioner second-opinion review of the
patient's case. It is strictly two-phase and human-gated: PROPOSE first (no money
moves), then CONFIRM only after the user explicitly approves. The agent cannot
self-approve — the confirm step requires an approval token the user must provide.

## Hard rules
- NEVER run the confirm step without the user's explicit approval in this conversation.
- NEVER invent or guess the approval token. It comes only from the proposal output,
  and the user must affirm they want to proceed before you use it to confirm.
- Test mode only. The script refuses non-test Stripe keys.
- This is a second-opinion review, not a diagnosis or treatment. Say so.

## Phase 1 — Propose (no charge)
1. Determine the amount (default $49.00 = 4900 cents for a second-opinion review) and
   the provider label.
2. Run:
   `python3 ${HERMES_SKILL_DIR}/scripts/gated_payment.py propose \
      --amount-cents 4900 --description "second-opinion review" \
      --provider "<provider label>" --patient minzaliya`
3. The script returns a `proposal_id`, an `approval_token`, and a `quote`. Present the
   quote to the user clearly: what they'd pay, for what, and that NO charge has been
   made yet. Show the finding that motivates it (e.g. the corpus-atrophy serologic
   pattern from the lab analysis) so the action is justified, not arbitrary.
4. Ask the user explicitly: do you approve this payment? Wait for their answer.
   Do NOT proceed on a vague or implied yes — require a clear approval.

## Phase 2 — Confirm (charges, test mode) — ONLY after explicit approval
5. When and only when the user clearly approves, run:
   `python3 ${HERMES_SKILL_DIR}/scripts/gated_payment.py confirm \
      --proposal-id <id> --approval-token <token>`
   (requires STRIPE_API_KEY=sk_test_... in the environment.)
6. The script creates and confirms a Stripe test-mode PaymentIntent and returns
   `status: succeeded` with a `payment_intent_id`. Report this to the user: the
   payment succeeded in test mode, the reference id, and that it's visible in the
   Stripe dashboard. No real money moved.
7. If the user declines, do nothing further — the proposal simply remains pending and
   no charge occurs.

## Reporting
- On success: confirm the test payment, give the PaymentIntent id, and state that a
  second-opinion review has been arranged (test mode for this demo).
- Always reiterate: this arranges a human clinician's review; it is not medical advice
  from the agent, and the agent has not diagnosed anything.

## Pitfalls
- Do NOT skip the proposal phase and charge directly — there is no such path; confirm
  requires a proposal id and token that only the propose phase creates.
- Do NOT treat the agent's own reasoning as approval. Approval is the human's word.
- Do NOT raise the amount above the script's spend cap; it will be rejected.
- Do NOT use this for anything other than the allowed second-opinion review.
- The payment script allow-lists the `--description` value. Use exactly
  `--description "second-opinion review"`; put clinical context (e.g. atrophic gastritis
  findings, thyroid markers, surveillance questions) in the user-facing motivation, not
  in the script description, or the proposal will be rejected.
- If the confirm phase fails because the Stripe Python package is missing, install it
  with `python3 -m pip install stripe` and retry the same confirm command. This is a
  setup fix, not a reason to abandon the already-approved proposal.

## Verification
Succeeded if: a proposal was created (no charge), the quote and motivation were shown,
the user explicitly approved, the confirm step returned status succeeded with a
PaymentIntent id, and the user was told it was a test-mode payment for a clinician
second-opinion review. If the user did not approve, no charge was made.
