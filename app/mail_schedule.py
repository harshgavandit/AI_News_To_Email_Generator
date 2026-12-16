"""Automated daily morning delivery scheduler for subscribed mailboxes."""
from datetime import UTC, datetime, timedelta
from html import escape
import logging
import os
import smtplib
import time
import zoneinfo

from app import public_mail
from app.brand import DAILY_SUBJECT
from app.launch_store import get_store
from app.mail_capacity import batch_sender, mail_capacity
from app.web_digest import markdown_text, public_site, safe_email_html, safe_href

logger = logging.getLogger(__name__)


def canonical_mail_timezone(timezone_str: str) -> str:
    """Keep legacy browser time zones working on runners without their aliases."""
    return "Asia/Kolkata" if timezone_str == "Asia/Calcutta" else timezone_str


def next_morning(timezone_str: str, dt: datetime | None = None) -> float:
    """Calculate the UTC timestamp for 8:00 AM in the given local timezone."""
    tz = UTC if timezone_str == "UTC" else zoneinfo.ZoneInfo(canonical_mail_timezone(timezone_str))
    if dt is None:
        dt = datetime.now(UTC)
    elif dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)

    local_dt = dt.astimezone(tz)
    # Check if 8 AM local time today is still in the future
    today_eight = datetime(local_dt.year, local_dt.month, local_dt.day, 8, 0, 0, tzinfo=tz)
    if today_eight > local_dt:
        return today_eight.astimezone(UTC).timestamp()

    # Otherwise next day at 8 AM local time
    next_day = local_dt.date() + timedelta(days=1)
    next_eight = datetime(next_day.year, next_day.month, next_day.day, 8, 0, 0, tzinfo=tz)
    return next_eight.astimezone(UTC).timestamp()


def next_subscription_morning(timezone_str: str, moment: datetime) -> tuple[str, float]:
    """Resolve a saved zone and advance a due subscription to its next morning."""
    timezone_str = canonical_mail_timezone(timezone_str)
    try:
        return timezone_str, next_morning(timezone_str, moment)
    except (zoneinfo.ZoneInfoNotFoundError, ValueError):
        logger.warning("morning_mail_timezone_fallback timezone=UTC")
        # This brief is already due. Avoid a second send at 8 a.m. UTC today.
        tomorrow = moment.astimezone(UTC).date() + timedelta(days=1)
        return "UTC", datetime(tomorrow.year, tomorrow.month, tomorrow.day, 8, tzinfo=UTC).timestamp()


def unsubscribe_token_for(mailbox: str) -> str:
    """Create a tamper-proof unsubscribe token for a mailbox."""
    return public_mail.seal("unsubscribe", mailbox, 180 * 86400)


def build_unsubscribe_url(mailbox: str) -> str:
    token = unsubscribe_token_for(mailbox)
    return f"{public_site()}/api/mail/unsubscribe/{token}"


def with_unsubscribe(brief, url, *, scheduled=False):
    url = safe_href(url)
    if "introduction" in brief and "articles" in brief:
        html = safe_email_html(brief, url, scheduled=scheduled)
    else:
        # Older stored messages may carry only the rendered formats.
        link = f'<p><a href="{escape(url, quote=True)}">Unsubscribe from morning briefs</a></p>'
        html = brief["html"]
        html = html.replace("</body>", f"{link}</body>") if "</body>" in html else html + link
    listen = f"Listen to today's brief: {public_site()}/?view=briefing&listen=1\n\n" if scheduled else ""
    support = f"Find the brief useful? Buy me a coffee: {public_site()}/coffee.html\n\n" if scheduled else ""
    return dict(brief, html=html, markdown=f'{brief["markdown"]}\n\n{listen}{support}Unsubscribe: {url}')


def _curiosity_rows(cards):
    rows_html, rows_markdown, ids = [], [], []
    for card in cards:
        title = str(card.get("title", ""))[:500]
        summary = str(card.get("summary", ""))[:900]
        company = str(card.get("company") or card.get("publisher") or "Technology")[:140]
        publisher = str(card.get("publisher") or "Original source")[:140]
        url = safe_href(card.get("url"))
        if not title or not summary or url == "#":
            continue
        safe_url = escape(url, quote=True)
        minutes = card.get("read_minutes")
        meta = f"{company} · {publisher}" + (f" · {int(minutes)} min read" if isinstance(minutes, int) and minutes > 0 else "")
        rows_html.append(
            '<li style="margin:0 0 16px;">'
            f'<h3 style="font:600 16px/1.4 Arial,sans-serif;margin:0 0 5px;">'
            f'<a href="{safe_url}" style="color:#0b3a78;">{escape(title)}</a></h3>'
            f'<p style="font-size:12px;color:#5b6b80;margin:0 0 6px;">{escape(meta)}</p>'
            f'<p style="font-size:13px;line-height:1.6;margin:0 0 5px;">{escape(summary)}</p>'
            f'<a href="{safe_url}" style="font-size:12px;color:#0b3a78;">Read the original source →</a></li>'
        )
        rows_markdown.append(
            f'- **{markdown_text(title)}** — {markdown_text(meta)}\n'
            f'  {markdown_text(summary)}\n  Original source: {url}'
        )
        ids.append(card.get("id"))
    return rows_html, rows_markdown, ids


def _weekly_postmortem_block(card):
    """One reviewed postmortem with its problem, response and outcome, linked to the original write-up."""
    steps = card.get("breakdown") if isinstance(card.get("breakdown"), dict) else {}
    rows = [(label, str(steps.get(key) or "").strip()[:320]) for key, label in
            (("problem", "The problem"), ("approach", "What they did"), ("result", "The result"))]
    title = str(card.get("title", ""))[:500]
    url = safe_href(card.get("url"))
    if not title or url == "#" or not all(text for _, text in rows):
        return "", ""
    company = str(card.get("company") or card.get("publisher") or "")[:140]
    safe_url = escape(url, quote=True)
    html = ('<h2 style="font:600 20px/1.3 Georgia,serif;color:#0b1f3a;margin:0 0 6px;">Postmortem of the week</h2>'
            '<p style="font-size:12px;color:#5b6b80;margin:0 0 12px;">One real incident, what went wrong and how the team '
            'handled it. A new one every Monday.</p>'
            f'<h3 style="font:600 16px/1.4 Arial,sans-serif;margin:0 0 5px;"><a href="{safe_url}" style="color:#0b3a78;">'
            f'{escape(title)}</a></h3>'
            f'<p style="font-size:12px;color:#5b6b80;margin:0 0 8px;">{escape(company)}</p>'
            + "".join(f'<p style="font-size:13px;line-height:1.6;margin:0 0 6px;"><strong>{escape(label)}:</strong> '
                      f'{escape(text)}</p>' for label, text in rows)
            + f'<a href="{safe_url}" style="font-size:12px;color:#0b3a78;">Read the full postmortem →</a>')
    markdown = ("## Postmortem of the week\n\n"
                f"**{markdown_text(title)}** — {markdown_text(company)}\n\n"
                + "\n".join(f"- {label}: {markdown_text(text)}" for label, text in rows)
                + f"\n\nOriginal source: {url}")
    return html, markdown


def append_curiosity_section(brief, cards, suggestions=(), weekly=None):
    """Append the reader's saved cards, today's suggestions and, on Mondays, the postmortem of the week."""
    saved_html, saved_markdown, saved_ids = _curiosity_rows(list(cards)[:5])
    weekly_html, weekly_markdown = _weekly_postmortem_block(weekly) if weekly and weekly.get("id") not in saved_ids else ("", "")
    shown = {*saved_ids, *([weekly.get("id")] if weekly_html else [])}
    picks = [card for card in suggestions if card.get("id") not in shown][:max(0, 5 - len(saved_ids))]
    suggested_html, suggested_markdown, _ = _curiosity_rows(picks)
    if not saved_html and not suggested_html and not weekly_html:
        return brief
    blocks_html, blocks_markdown = [], []
    if saved_html:
        blocks_html.append('<h2 style="font:600 20px/1.3 Georgia,serif;color:#0b1f3a;margin:0 0 16px;">Your Curiosity Cards</h2>'
                           f'<ul style="list-style:none;padding:0;margin:0 0 8px;">{"".join(saved_html)}</ul>')
        blocks_markdown.append("## Your Curiosity Cards\n\n" + "\n\n".join(saved_markdown))
    if suggested_html:
        blocks_html.append('<h2 style="font:600 20px/1.3 Georgia,serif;color:#0b1f3a;margin:0 0 6px;">Worth your curiosity today</h2>'
                           '<p style="font-size:12px;color:#5b6b80;margin:0 0 16px;">Engineering deep dives picked from '
                           'Curiosity Cards. A new set every morning.</p>'
                           f'<ul style="list-style:none;padding:0;margin:0;">{"".join(suggested_html)}</ul>')
        blocks_markdown.append("## Worth your curiosity today\n\nEngineering deep dives picked from Curiosity Cards.\n\n"
                               + "\n\n".join(suggested_markdown))
    if weekly_html:
        blocks_html.append(f'<div style="margin:16px 0 0;padding:16px;border-radius:8px;background:#f3f7fc;">{weekly_html}</div>')
        blocks_markdown.append(weekly_markdown)
    section_html = ('<section style="margin:28px 0 0;padding:20px 0 0;border-top:2px solid #d6e4f5;">'
                    + "".join(blocks_html) + "</section>")
    return dict(brief, markdown=f'{brief["markdown"]}\n\n' + "\n\n".join(blocks_markdown),
                html=brief["html"].replace("</body>", f"{section_html}</body>")
                if "</body>" in brief["html"] else brief["html"] + section_html)


SUGGESTIONS_PER_DAY = 3


_LIBRARY_TTL = 300


def _evergreen_cards():
    """Reviewed seed cards, built once per process: a morning run asks for them once per reader."""
    global _EVERGREEN
    if _EVERGREEN is None:
        from copy import deepcopy
        from app.curiosity import _card, featured_seeds
        _EVERGREEN = tuple(_card(deepcopy(article), {}) for article in featured_seeds())
    return _EVERGREEN


_EVERGREEN = None


def _library(store):
    """Saved discovery cards, shared by every reader in a run for a few minutes instead of one query each."""
    cached = getattr(store, "_morning_library", None)
    if cached and time.monotonic() - cached[0] < _LIBRARY_TTL:
        return cached[1]
    cards = tuple(store.curiosity_library(120))
    try:
        store._morning_library = (time.monotonic(), cards)
    except AttributeError:  # test doubles without attributes
        pass
    return cards


def curiosity_suggestions(store, mailbox, moment=None, count=SUGGESTIONS_PER_DAY):
    """Daily Curiosity Card picks: a fresh discovery plus evergreen deep dives, new each morning.

    Each mailbox walks its own shuffled order of the card shelf, a few cards a day, so picks
    do not repeat until the shelf has been read through. No model call is made here.
    """
    import hashlib
    moment = moment or datetime.now(UTC)
    day = int(moment.timestamp() // 86400)
    order = lambda card: hashlib.sha256(f"{mailbox}:{card['id']}".encode()).hexdigest()  # noqa: E731
    try:
        evergreen = sorted(_evergreen_cards(), key=order)
    except Exception as error:
        logger.warning("curiosity_suggestions_unavailable error_type=%s", type(error).__name__)
        evergreen = []
    try:
        discoveries = sorted((card for card in _library(store) if card.get("url")), key=order)
    except Exception as error:
        logger.warning("curiosity_library_unavailable error_type=%s", type(error).__name__)
        discoveries = []

    def take(cards, amount):
        if not cards or amount <= 0:
            return []
        start = (day * amount) % len(cards)
        return [cards[(start + index) % len(cards)] for index in range(min(amount, len(cards)))]

    picks = take(discoveries, 1)
    for card in take(evergreen, count):
        if len(picks) < count and card["id"] not in {pick["id"] for pick in picks}:
            picks.append(card)
    for card in take(discoveries, count):  # Top up if there are few evergreen cards.
        if len(picks) < count and card["id"] not in {pick["id"] for pick in picks}:
            picks.append(card)
    return [dict(card) for card in picks]


def weekly_postmortem_for(moment=None, timezone_str=None):
    """The postmortem of the week, only on the reader's local Monday so it arrives once a week."""
    from app.curiosity import postmortem_of_the_week
    moment = moment or datetime.now(UTC)
    try:
        local = moment.astimezone(zoneinfo.ZoneInfo(canonical_mail_timezone(timezone_str or "UTC")))
    except (zoneinfo.ZoneInfoNotFoundError, ValueError):
        local = moment.astimezone(UTC)
    if local.weekday() != 0:
        return None
    try:
        return postmortem_of_the_week(local)
    except Exception as error:
        logger.warning("weekly_postmortem_unavailable error_type=%s", type(error).__name__)
        return None


def weekly_recap_for(store, moment=None, timezone_str=None):
    """Last week's recap, only on the reader's local Monday."""
    from app import weekly_recap
    moment = moment or datetime.now(UTC)
    try:
        local = moment.astimezone(zoneinfo.ZoneInfo(canonical_mail_timezone(timezone_str or "UTC")))
    except (zoneinfo.ZoneInfoNotFoundError, ValueError):
        local = moment.astimezone(UTC)
    if local.weekday() != 0:
        return None
    try:
        week = weekly_recap.last_complete_week(moment)
        cached = getattr(store, "_morning_recap", None)
        if cached and cached[0] == week:
            return cached[1]
        payload = weekly_recap.load(store, week)
        try:
            store._morning_recap = (week, payload)  # one read per run, not one per reader
        except AttributeError:
            pass
        return payload
    except Exception as error:  # noqa: BLE001 - the brief goes out without it
        logger.warning("weekly_recap_unavailable error_type=%s", type(error).__name__)
        return None


def morning_curiosity(store, mailbox, brief, moment=None, timezone_str=None):
    from app import weekly_recap
    brief = append_curiosity_section(brief, store.curiosity_selection(mailbox), curiosity_suggestions(store, mailbox, moment),
                                     weekly_postmortem_for(moment, timezone_str))
    return weekly_recap.append_to_brief(brief, weekly_recap_for(store, moment, timezone_str), public_site())


def personalized_morning_brief(store, mailbox, fallback, load_events):
    """Return the brief and, when it should be skipped, the reason."""
    from app import ai_insights, radar_store
    followed_only = False
    try:
        saved = radar_store.profiles(store, [mailbox]).get(mailbox)
        if not saved:
            return fallback, None
        followed_only = saved.get("delivery_mode") == "material_updates"
        profile = ai_insights.RadarProfile.model_validate(saved)
        seen = radar_store.histories(store, [mailbox]).get(mailbox, {})
        result = ai_insights.catchup(store, profile, seen, hours=24,
                                     pool=load_events(), followed_only=followed_only)
        if result.get("brief"):
            return result["brief"], None
        if followed_only:
            return None, "no_material_updates" if result.get("status") in {"empty", "caught_up"} else "radar_unavailable"
        # Nothing new for this reader's radar: the daily brief still arrives with the day's news.
    except Exception as error:
        logger.warning("radar_mail_fallback error_type=%s", type(error).__name__)
        if followed_only:
            return None, "radar_unavailable"
    return fallback, None


def log_morning_mail_skips(skipped):
    if skipped:
        logger.warning("morning_mail_skipped %s", " ".join(f"{key}={value}" for key, value in sorted(skipped.items())))


def morning_event_loader(store):
    from functools import lru_cache
    from app import event_intelligence

    @lru_cache(maxsize=1)
    def load():
        return event_intelligence.catalog(store, hours=24, limit=160)

    return load


def run_due_subscriptions(generate_fn):
    """Run due morning briefs for active subscriptions with atomic claiming and retry safety."""
    store = get_store()
    if not store:
        return {"sent": 0, "unconfirmed": 0}
    if batch_sender() and os.getenv("MAIL_PILOT_MODE") != "1":
        from app.mail_batches import run_batch_worker
        return run_batch_worker(store, generate_fn)

    now = time.time()
    due = store.due_subscriptions(now)
    if not due:
        return {"sent": 0, "unconfirmed": 0}
    brief = generate_fn()
    load_events = morning_event_loader(store)
    sent = 0
    unconfirmed = 0
    # Why a due brief was not sent, as counts only (never addresses), for the job summary.
    skipped = {}

    def skip(reason):
        skipped[reason] = skipped.get(reason, 0) + 1

    for sub in due:
        mailbox = sub["mailbox"]
        if not public_mail.is_pilot_address(sub["email"]):
            skip("outside_pilot")
            continue
        if store.suppressed(mailbox):
            skip("suppressed")
            continue
        # Claim atomically so concurrent workers do not double-send
        if not store.claim_subscription(mailbox, now, lease_time=180):
            skip("claimed_by_another_run")
            continue

        email = sub["email"]
        tz_str, next_run = next_subscription_morning(sub["timezone"], datetime.now(UTC))
        unsub_url = build_unsubscribe_url(mailbox)

        ident = public_mail.digest_key(f"daily:{mailbox}:{sub['next_run']}")
        day = public_mail.day()
        content, reason = personalized_morning_brief(store, mailbox, brief, load_events)
        if content is None:
            skip(reason or "brief_unavailable")
            store.reschedule_subscription(mailbox, next_run)
            continue
        history = content.get("_catchup")
        policies = [(f"mail:{mailbox}", day, 3), *mail_capacity().policies(day, "digests")]
        state, _ = store.reserve_delivery(ident, policies,
            **({"event_mailbox": mailbox, "event_history": history} if history else {}))
        if state != "new":
            skip("daily_limit" if state == "limited" else "already_delivered")
            store.reschedule_subscription(mailbox, next_run)
            continue
        # Advance before contacting the provider so a timeout is never replayed.
        store.reschedule_subscription(mailbox, next_run)
        if not store.subscription(mailbox)["enabled"]:
            skip("unsubscribed")
            continue
        message = with_unsubscribe(content, unsub_url, scheduled=True)
        message = morning_curiosity(store, mailbox, message, timezone_str=tz_str)
        try:
            accepted = public_mail.send_message(
                email,
                DAILY_SUBJECT,
                message["markdown"],
                message["html"],
                ident,
                unsubscribe_url=unsub_url,
            )
            store.record_delivery(ident, accepted)
            sent += 1
        except (OSError, smtplib.SMTPException):
            # Ambiguous transport error or failure: prevent duplicate by rescheduling to next morning
            unconfirmed += 1

    log_morning_mail_skips(skipped)
    return {"sent": sent, "unconfirmed": unconfirmed, **({"skipped": skipped} if skipped else {})}
