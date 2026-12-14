"""Google Calendar REST API client and the mapping between Google events and AutoLife events.

Docs: https://developers.google.com/calendar/api/v3/reference/events
"""

import logging
import re
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from urllib.parse import quote
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import httpx

from app.core.recurrence import RecurrenceError, normalize_rule
from app.integrations.google.gmail import html_to_text
from app.integrations.google.http import GoogleError, request

logger = logging.getLogger(__name__)

API = "https://www.googleapis.com/calendar/v3/calendars/primary"
SYNC_WINDOW_PAST = timedelta(days=30)
PAGE_SIZE = 250


@dataclass
class GoogleEvent:
    """A Google event reduced to what AutoLife stores."""

    id: str
    etag: str | None
    cancelled: bool
    recurring_event_id: str | None = None
    original_start: datetime | None = None
    title: str = ""
    description: str | None = None
    location: str | None = None
    start_at: datetime | None = None
    end_at: datetime | None = None
    all_day: bool = False
    timezone: str = "UTC"
    recurrence_rule: str | None = None
    excluded_starts: list[datetime] = field(default_factory=list)
    unsupported: str | None = None  # why it can't be represented (skipped by the sync)


def _zone(name: str | None, fallback: str) -> str:
    for candidate in (name, fallback):
        if candidate:
            try:
                ZoneInfo(candidate)
                return candidate
            except (ZoneInfoNotFoundError, ValueError):
                continue
    return "UTC"


def _local_midnight(d: date, tz: str) -> datetime:
    return datetime.combine(d, time(0), tzinfo=ZoneInfo(tz)).astimezone(UTC)


def _when(value: dict[str, Any], tz: str) -> tuple[datetime, bool]:
    if "dateTime" in value:
        return datetime.fromisoformat(value["dateTime"].replace("Z", "+00:00")).astimezone(
            UTC
        ), False
    return _local_midnight(date.fromisoformat(value["date"]), tz), True


_EXDATE = re.compile(r"^EXDATE(?P<params>(;[^:]*)?):(?P<values>.+)$", re.IGNORECASE)


def _parse_exdates(line: str, tz: str) -> list[datetime]:
    m = _EXDATE.match(line.strip())
    if not m:
        return []
    params = dict(p.split("=", 1) for p in m.group("params").strip(";").split(";") if "=" in p)
    zone = ZoneInfo(_zone(params.get("TZID"), tz))
    out = []
    for raw in m.group("values").split(","):
        raw = raw.strip()
        try:
            if len(raw) == 8:  # VALUE=DATE
                out.append(datetime.strptime(raw, "%Y%m%d").replace(tzinfo=zone).astimezone(UTC))
            elif raw.endswith("Z"):
                out.append(datetime.strptime(raw, "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC))
            else:
                out.append(
                    datetime.strptime(raw, "%Y%m%dT%H%M%S").replace(tzinfo=zone).astimezone(UTC)
                )
        except ValueError:
            logger.warning("ignoring unparseable EXDATE %r", raw)
    return out


def from_google(item: dict[str, Any], calendar_tz: str) -> GoogleEvent:
    ev = GoogleEvent(
        id=item["id"],
        etag=item.get("etag"),
        cancelled=item.get("status") == "cancelled",
        recurring_event_id=item.get("recurringEventId"),
    )
    tz = _zone((item.get("start") or {}).get("timeZone"), calendar_tz)
    ev.timezone = tz
    if item.get("originalStartTime"):
        ev.original_start, _ = _when(item["originalStartTime"], tz)
    if ev.cancelled:
        return ev
    if item.get("eventType") == "workingLocation":
        ev.unsupported = "working location"
        return ev
    ev.title = (item.get("summary") or "(No title)").strip()[:300]
    if item.get("description"):
        text = html_to_text(item["description"]).strip()
        ev.description = text[:10_000] or None
    ev.location = (item.get("location") or "").strip()[:300] or None
    ev.start_at, ev.all_day = _when(item["start"], tz)
    ev.end_at, _ = _when(item["end"], tz)
    if ev.end_at <= ev.start_at:
        ev.end_at = ev.start_at + (timedelta(days=1) if ev.all_day else timedelta(minutes=15))
    rules = [r for r in item.get("recurrence", []) if r.upper().startswith("RRULE:")]
    if len(rules) > 1 or any(r.upper().startswith("RDATE") for r in item.get("recurrence", [])):
        ev.unsupported = "multiple recurrence rules"
        return ev
    if rules:
        try:
            ev.recurrence_rule = normalize_rule(rules[0])
        except RecurrenceError as exc:
            ev.unsupported = f"recurrence: {exc}"
            return ev
        for line in item.get("recurrence", []):
            if line.upper().startswith("EXDATE"):
                ev.excluded_starts += _parse_exdates(line, tz)
    return ev


def to_google(
    *,
    title: str,
    description: str | None,
    location: str | None,
    start_at: datetime,
    end_at: datetime,
    all_day: bool,
    timezone: str,
    recurrence_rule: str | None,
) -> dict[str, Any]:
    zone = ZoneInfo(timezone)
    if all_day:
        start = {"date": start_at.astimezone(zone).date().isoformat(), "dateTime": None}
        end = {"date": end_at.astimezone(zone).date().isoformat(), "dateTime": None}
    else:
        start = {
            "dateTime": start_at.astimezone(zone).isoformat(),
            "timeZone": timezone,
            "date": None,
        }
        end = {"dateTime": end_at.astimezone(zone).isoformat(), "timeZone": timezone, "date": None}
    return {
        "summary": title,
        "description": description or "",
        "location": location or "",
        "start": start,
        "end": end,
        "recurrence": [f"RRULE:{recurrence_rule}"] if recurrence_rule else [],
    }


@dataclass
class ListResult:
    items: list[dict[str, Any]]
    next_sync_token: str | None
    calendar_tz: str


class GoogleCalendarClient:
    def __init__(self, client: httpx.AsyncClient, token: str):
        self.client = client
        self.token = token

    async def list_changes(self, sync_token: str | None, now: datetime) -> ListResult:
        """All events changed since `sync_token`, or a full listing when it's None.
        Raises GoogleError with code google_gone when the token expired (do a full sync)."""
        items: list[dict[str, Any]] = []
        page_token: str | None = None
        calendar_tz = "UTC"
        while True:
            params: dict[str, Any] = {"maxResults": PAGE_SIZE, "singleEvents": "false"}
            if sync_token:
                params["syncToken"] = sync_token
            else:
                params["timeMin"] = (now - SYNC_WINDOW_PAST).isoformat()
                params["showDeleted"] = "false"
            if page_token:
                params["pageToken"] = page_token
            resp = await request(
                self.client, "GET", f"{API}/events", self.token, "read your calendar", params=params
            )
            body = resp.json()
            calendar_tz = body.get("timeZone") or calendar_tz
            items += body.get("items", [])
            page_token = body.get("nextPageToken")
            if not page_token:
                return ListResult(items, body.get("nextSyncToken"), calendar_tz)

    async def insert(self, body: dict[str, Any]) -> dict[str, Any]:
        resp = await request(
            self.client, "POST", f"{API}/events", self.token, "add the event", json=body
        )
        return resp.json()

    async def patch(self, event_id: str, body: dict[str, Any]) -> dict[str, Any]:
        resp = await request(
            self.client,
            "PATCH",
            f"{API}/events/{quote(event_id)}",
            self.token,
            "update the event",
            json=body,
        )
        return resp.json()

    async def delete(self, event_id: str) -> None:
        try:
            await request(
                self.client,
                "DELETE",
                f"{API}/events/{quote(event_id)}",
                self.token,
                "delete the event",
            )
        except GoogleError as exc:
            if exc.status in (404, 410):  # already gone at Google: that's the goal
                return
            raise

    async def cancel_instance(self, event_id: str, occurrence_start: datetime) -> None:
        resp = await request(
            self.client,
            "GET",
            f"{API}/events/{quote(event_id)}/instances",
            self.token,
            "find the occurrence",
            params={
                "timeMin": (occurrence_start - timedelta(days=1)).isoformat(),
                "timeMax": (occurrence_start + timedelta(days=1)).isoformat(),
                "showDeleted": "false",
            },
        )
        for inst in resp.json().get("items", []):
            orig = inst.get("originalStartTime") or {}
            start, _ = _when(orig, (orig.get("timeZone") or "UTC")) if orig else (None, False)
            if start == occurrence_start:
                await self.delete(inst["id"])
                return
        raise GoogleError(
            "Couldn't find that occurrence in Google Calendar.", status=404, code="google_not_found"
        )
