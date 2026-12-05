"""Run the site's scheduled jobs here (GitHub Actions) against the production database.

Usage:
  python -m scripts.run_site_jobs hourly   # due morning briefs, then the intelligence update
  python -m scripts.run_site_jobs mail     # due morning briefs only
  python -m scripts.run_site_jobs recap    # last week's recap snapshot
  python -m scripts.run_site_jobs snapshots  # shared front-page payloads (also hourly and after sweeps)

Vercel only serves pages and API requests. Everything on a schedule (publisher sweeps,
morning mail, watches and alerts, the AI index and briefing, device alerts and the weekly
recap) runs on GitHub's runners, which write to the same database. Each job keeps the
site's own rules: the same leases, one delivery per subscription per day, and the same
AI budget.
"""

import argparse
import json
import logging
import os
import sys
import time

from fastapi import HTTPException
from sqlalchemy.exc import OperationalError, SQLAlchemyError

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("site_jobs")
logging.getLogger("httpx").setLevel(logging.WARNING)

# Mail older than this was due before the previous hourly run and should have gone out.
MAIL_BACKLOG_SECONDS = 2 * 3600
AI_ISSUE_HELP = {
    "authentication": "OpenAI rejected OPENAI_API_KEY (401). Create a new key and update the OPENAI_API_KEY "
    "repository secret. See docs/LAUNCH.md.",
    "permission": "The OpenAI key lacks permission for the configured models. Allow chat completions and "
    "embeddings for the key or project.",
    "quota": "The OpenAI account has no remaining quota or credit. Check billing on platform.openai.com.",
    "model_unavailable": "The configured OpenAI model is unavailable to this key. Check the OPENAI_MODEL and "
    "NEWS_AI_ANALYSIS_MODEL repository variables.",
}
MAIL_SETTINGS = (
    "MAIL_SESSION_SECRET",
    "MAIL_FROM",
    "SMTP_HOST",
    "SMTP_USER",
    "SMTP_PASS",
)
# Counts and statuses only: the raw job result can hold model output and must not be logged.
INTELLIGENCE_KEYS = (
    "status",
    "monitoring_status",
    "watches_checked",
    "alerts_created",
    "index_status",
    "indexed",
    "brief_status",
    "ai_issue",
    "push_status",
    "push_sent",
    "watch_agent_status",
    "watch_agent_checked",
    "watch_agent_alerts",
    "watch_agent_candidates",
    "watch_agent_model_calls",
    "editor_status",
    "editor_candidates",
    "editor_model_calls",
    "editor_queued",
)
RECAP_KEYS = ("recap_status", "week", "editor_recap_status", "editor_recap_queued")
ACCEPTED_INDEX = {"updated", "current", "disabled", "budget_limited"}
ACCEPTED_BRIEF = {"answered", "current", "disabled", "insufficient", "budget_limited"}


def summary(title, values):
    """Append a small table to the job summary; values never include secrets or recipients."""
    path = os.getenv("GITHUB_STEP_SUMMARY")
    if not path:
        return
    rows = "".join(
        f"| {key} | {value} |\n"
        for key, value in values.items()
        if value not in (None, "")
    )
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(f"### {title}\n\n| Item | Value |\n| --- | --- |\n{rows}\n")


def deliver_mail():
    """Send morning briefs that are due; returns a workflow exit code."""
    from app import public_mail, server

    if not public_mail.delivery_ready():
        if os.getenv("PUBLIC_EMAIL_ENABLED") == "1":
            missing = [name for name in MAIL_SETTINGS if not os.getenv(name)]
            print(
                "::error::Morning mail is enabled but this runner cannot send it. Add these repository "
                f"secrets from Vercel: {', '.join(missing) or 'a mail transport (SMTP_* or MY_EMAIL/APP_PASSWORD)'}."
            )
            summary("Morning mail", {"status": "missing settings"})
            return 1
        print(
            "::notice::Morning mail is off (repository variable PUBLIC_EMAIL_ENABLED is not 1)."
        )
        summary("Morning mail", {"status": "off"})
        return 0
    try:
        result = server.run_morning_delivery()
    except HTTPException as error:
        # Stale sources or no current stories: the next run tries again with fresher news.
        print(f"::warning::Morning mail waited: {error.detail}")
        summary("Morning mail", {"status": "waiting", "reason": error.detail})
        return 0
    shown = {key: result.get(key) for key in ("status", "sent", "unconfirmed")}
    shown.update({f"not sent: {reason}": count for reason, count in (result.get("skipped") or {}).items()})
    logger.info("Morning mail: %s", shown)
    backlog = server.source_store().mail_backlog(time.time())
    summary(
        "Morning mail",
        {**shown, "due now": backlog.get("due"), "queued": backlog.get("queued")},
    )
    oldest = max(
        backlog.get("oldest_due_seconds") or 0,
        backlog.get("oldest_queued_seconds") or 0,
    )
    if result.get("unconfirmed"):
        print("::error::Some morning briefs were started without a confirmed send.")
        return 1
    if oldest > MAIL_BACKLOG_SECONDS:
        print("::error::Morning mail has been due for more than two hours.")
        return 1
    return 0


def intelligence():
    """Watches, alerts, the AI index and briefing, device alerts and editor drafts."""
    from app import server

    result = server.run_intelligence_check(server.source_store())
    shown = {key: result.get(key) for key in INTELLIGENCE_KEYS}
    logger.info("Intelligence: %s", json.dumps(shown))
    summary("Intelligence update", shown)
    if result["status"] == "already_started":
        return 0
    if result.get("push_status") == "failed":
        print(
            "::warning::Device alerts failed in this run; feeds and mail are unaffected."
        )
    issue = result.get("ai_issue")
    if issue in AI_ISSUE_HELP:
        print(f"::error::{AI_ISSUE_HELP[issue]}")
    elif issue:
        print(
            f"::warning::AI provider issue ({issue}). The next hourly run retries indexing and the briefing."
        )
    if result.get("ai_action_required"):
        return 1
    transient = issue is not None
    index_ok = result.get("index_status") in ACCEPTED_INDEX or (
        transient and result.get("index_status") == "provider_unavailable"
    )
    brief_ok = result.get("brief_status") in ACCEPTED_BRIEF or (
        transient and result.get("brief_status") == "unavailable"
    )
    if not (index_ok and brief_ok):
        print(
            f"::error::Intelligence update did not finish (index {result.get('index_status')}, "
            f"briefing {result.get('brief_status')})."
        )
        return 1
    return 0


def build_snapshots():
    """Shared front-page payloads the site reads instead of computing (app.snapshots)."""
    from app import server, snapshots

    try:
        statuses = snapshots.build_if_due(server.source_store())
    except SQLAlchemyError as error:
        logger.warning("Snapshot storage unavailable: %s", type(error).__name__)
        statuses = {"snapshot storage": "failed"}
    logger.info("Snapshots: %s", statuses)
    summary("Front-page snapshots", statuses)
    failed = [key for key, status in statuses.items() if status == "failed"]
    if failed:
        # The site computes these itself, as before, until the next run builds them.
        print(f"::warning::Snapshots not rebuilt: {', '.join(failed)}. The site computes them meanwhile.")
    return 0


def recap():
    from app import editor_agent, server, weekly_recap

    store = server.source_store()
    week = weekly_recap.last_complete_week()
    try:
        editor = editor_agent.draft_recap(store, week)
    except SQLAlchemyError as error:
        logger.warning("editor_recap_unavailable type=%s", type(error).__name__)
        editor = {"editor_recap_status": "unavailable"}
    status = weekly_recap.prepare(store)
    shown = {
        key: value
        for key, value in {"recap_status": status, "week": week, **editor}.items()
        if key in RECAP_KEYS
    }
    logger.info("Weekly recap: %s", shown)
    summary("Weekly recap", shown)
    if status == "unavailable":
        print(
            f"::warning::No recap could be built for {week} (no stored coverage for that week)."
        )
    return 0 if status in ("ready", "current", "partial", "unavailable") else 1


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("job", choices=("hourly", "mail", "intelligence", "recap", "snapshots"))
    args = parser.parse_args(argv)
    if not os.getenv("NEWS_DATABASE_URL"):
        print(
            "::error::Add the production NEWS_DATABASE_URL as a repository secret. See docs/LAUNCH.md."
        )
        return 1
    try:
        if args.job == "recap":
            return recap()
        if args.job == "snapshots":
            return build_snapshots()
        codes = []
        if args.job in ("hourly", "mail"):
            codes.append(deliver_mail())
        if args.job in ("hourly", "intelligence"):
            codes.append(intelligence())
        if args.job == "hourly":
            codes.append(build_snapshots())
        return max(codes)
    except OperationalError as error:
        from scripts.run_publisher_sweep import database_error

        print(database_error(error))
        return 1


if __name__ == "__main__":
    sys.exit(main())
