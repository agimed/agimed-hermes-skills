#!/usr/bin/env python3
"""
poll_and_deliver.py — poll the mock second-opinion service every N seconds, and the
instant the result is ready, deliver it to the user's Telegram chat WITHOUT being
prompted, then exit (self-terminating — no cron teardown needed).

Why a standalone background poller instead of a cron job:
  - Hermes cron is minute-grained; this demo needs 5s polling.
  - Cron-run sessions can't remove their own job (recursion guard). A background
    process simply exits when done, which is cleaner self-termination.

Launch (the agent backgrounds this after the order is placed):
  nohup python3 poll_and_deliver.py --order-id <id> \
      --interval 5 --max-seconds 90 \
      --telegram-chat-id <chat_id> &>/tmp/poller_<id>.log &

Delivery: posts directly to the Telegram Bot API using TELEGRAM_BOT_TOKEN from the
environment and the given chat id. This is the user's "home channel" — the same chat
where cron results and proactive messages land. Direct Bot API send is the most
reliable unprompted-delivery path for a standalone script (no dependence on the agent
loop or gateway routing).

Env required:
  TELEGRAM_BOT_TOKEN   the bot token (same one the Hermes gateway uses)
Args:
  --order-id           the second-opinion order to poll
  --telegram-chat-id   numeric chat id of the home channel
  --interval           poll seconds (default 5)
  --max-seconds        safety timeout so the poller never runs forever (default 120)
  --service-script     path to mock_second_opinion.py (default: alongside this file)
"""

import argparse
import json
import os
import subprocess
import sys
import time
import urllib.request
import urllib.parse
from pathlib import Path


def telegram_send(token, chat_id, text):
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    data = urllib.parse.urlencode({
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "Markdown",
    }).encode()
    req = urllib.request.Request(url, data=data)
    with urllib.request.urlopen(req, timeout=15) as resp:
        return resp.status == 200


def format_result(result):
    r = result["result"]
    recs = "\n".join(f"• {x}" for x in r["recommendations"])
    return (
        "🩺 *Second-opinion review is ready*\n\n"
        f"*Reviewer:* {r['reviewing_clinician']}\n\n"
        f"*Summary:* {r['review_summary']}\n\n"
        f"*Recommendations:*\n{recs}\n\n"
        f"_{r['disclaimer']}_\n\n"
        "This was delivered automatically — no need to ask. "
        "Please review these findings with your treating clinician."
    )


def load_from_env_file(env_path, key):
    """Minimal .env reader (no dependencies). Returns the value for `key` or ''.
    Reads only the requested key; supports KEY=value, optional quotes, # comments."""
    try:
        for raw in Path(env_path).read_text().splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, _, val = line.partition("=")
            if k.strip() == key:
                return val.strip().strip('"').strip("'")
    except FileNotFoundError:
        return ""
    return ""


def resolve_token(cli_token):
    """Token order: --telegram-token arg -> TELEGRAM_BOT_TOKEN env -> .env beside script."""
    if cli_token:
        return cli_token
    env_token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
    if env_token:
        return env_token
    return load_from_env_file(Path(__file__).parent / ".env", "TELEGRAM_BOT_TOKEN")


def resolve_chat_id(cli_chat_id):
    """Chat id order: --telegram-chat-id arg -> TELEGRAM_CHAT_ID env -> .env beside script."""
    if cli_chat_id:
        return cli_chat_id
    env_chat = os.environ.get("TELEGRAM_CHAT_ID", "")
    if env_chat:
        return env_chat
    return load_from_env_file(Path(__file__).parent / ".env", "TELEGRAM_CHAT_ID")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--order-id", required=True)
    ap.add_argument("--telegram-chat-id", default="",
                    help="numeric chat id; falls back to env then .env beside script")
    ap.add_argument("--telegram-token", default="",
                    help="bot token; falls back to env then to .env next to script")
    ap.add_argument("--interval", type=int, default=5)
    ap.add_argument("--max-seconds", type=int, default=120)
    ap.add_argument("--service-script",
                    default=str(Path(__file__).parent / "mock_second_opinion.py"))
    args = ap.parse_args()

    token = resolve_token(args.telegram_token)
    if not token:
        print("No Telegram token found (checked --telegram-token, TELEGRAM_BOT_TOKEN "
              "env, and .env next to script); cannot deliver.", file=sys.stderr)
        sys.exit(2)

    chat_id = resolve_chat_id(args.telegram_chat_id)
    if not chat_id:
        print("No Telegram chat id found (checked --telegram-chat-id, TELEGRAM_CHAT_ID "
              "env, and .env next to script); cannot deliver.", file=sys.stderr)
        sys.exit(2)

    deadline = time.time() + args.max_seconds
    while time.time() < deadline:
        try:
            out = subprocess.run(
                ["python3", args.service_script, "poll", "--order-id", args.order_id],
                capture_output=True, text=True, timeout=15,
            )
            status = json.loads(out.stdout.strip() or "{}")
        except Exception as e:  # noqa: BLE001
            print(f"poll error: {e}", file=sys.stderr)
            status = {"ready": False}

        if status.get("ready"):
            text = format_result(status)
            try:
                telegram_send(token, chat_id, text)
                print(f"delivered result for {args.order_id}")
            except Exception as e:  # noqa: BLE001
                print(f"delivery failed: {e}", file=sys.stderr)
                sys.exit(1)
            return  # self-terminate: result delivered, poller exits

        time.sleep(args.interval)

    # timed out without a result — tell the user once, then exit
    try:
        telegram_send(token, chat_id,
                      "⏳ Second-opinion review is taking longer than expected. "
                      "I'll keep your order on file; ask me to check again anytime.")
    except Exception:  # noqa: BLE001
        pass
    print(f"poller timed out for {args.order_id}", file=sys.stderr)


if __name__ == "__main__":
    main()