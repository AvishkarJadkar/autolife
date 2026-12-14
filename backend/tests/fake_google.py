"""An in-process fake of the Google endpoints AutoLife uses (OAuth, userinfo, Gmail, Calendar).

Installed with `app.integrations.google.http.set_transport(httpx.MockTransport(fake.handle))`,
so tests exercise the real HTTP code paths (URLs, params, headers, bodies) without the network.
It checks what a real Google would reject: wrong client secret, bad PKCE verifier, unknown or
expired tokens, missing scopes.
"""

import base64
import hashlib
import json
import uuid
import zlib
from dataclasses import dataclass, field
from email import message_from_bytes, policy
from typing import Any
from urllib.parse import parse_qs

import httpx

GMAIL = "https://www.googleapis.com/auth/gmail.readonly"
GMAIL_MODIFY = "https://www.googleapis.com/auth/gmail.modify"
GMAIL_SEND = "https://www.googleapis.com/auth/gmail.send"
CAL = "https://www.googleapis.com/auth/calendar.events"
ALL_SCOPES = ["openid", "email", GMAIL_MODIFY, GMAIL_SEND, CAL]


def b64(text: str) -> str:
    return base64.urlsafe_b64encode(text.encode()).decode().rstrip("=")


def gmail_message(
    mid: str,
    thread_id: str,
    *,
    sender: str,
    to: str = "ada@gmail.com",
    subject: str = "Hello",
    body: str = "Hi there",
    html: bool = False,
    labels: list[str] | None = None,
    ms: int = 1_800_000_000_000,
    extra_headers: dict[str, str] | None = None,
    attachments: list[tuple[str, str, bytes, str | None]] | None = None,
) -> dict[str, Any]:
    """attachments: (filename, mime type, content, Content-ID or None)."""
    headers = {
        "From": sender,
        "To": to,
        "Subject": subject,
        "Message-ID": f"<{mid}@mail.example>",
        **(extra_headers or {}),
    }
    mime = "text/html" if html else "text/plain"
    return {
        "id": mid,
        "threadId": thread_id,
        "labelIds": labels if labels is not None else ["INBOX", "UNREAD"],
        "snippet": body[:80],
        "internalDate": str(ms),
        "payload": {
            "mimeType": "multipart/alternative",
            "headers": [{"name": k, "value": v} for k, v in headers.items()],
            "parts": [
                {"partId": "0", "mimeType": mime, "filename": "", "body": {"data": b64(body)}},
                *(
                    {
                        "partId": str(i + 1),
                        "mimeType": amime,
                        "filename": name,
                        "headers": [{"name": "Content-ID", "value": f"<{cid}>"}] if cid else [],
                        "body": {
                            "size": len(content),
                            "attachmentId": "0~" + base64.urlsafe_b64encode(content).decode(),
                        },
                    }
                    for i, (name, amime, content, cid) in enumerate(attachments or [])
                ),
            ],
        },
    }


@dataclass
class FakeGoogle:
    client_id: str = "test-client-id"
    client_secret: str = "test-client-secret"
    email: str = "ada@gmail.com"
    sub: str = "google-sub-1"
    granted: list[str] = field(default_factory=lambda: list(ALL_SCOPES))
    # auth code -> PKCE challenge it was issued for
    codes: dict[str, str] = field(default_factory=dict)
    access_tokens: dict[str, list[str]] = field(default_factory=dict)  # token -> scopes
    refresh_tokens: set[str] = field(default_factory=set)
    revoked: list[str] = field(default_factory=list)
    token_requests: list[dict[str, str]] = field(default_factory=list)
    threads: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    sent: list[dict[str, Any]] = field(default_factory=list)
    events: dict[str, dict[str, Any]] = field(default_factory=dict)
    calendar_tz: str = "UTC"
    changes: list[tuple[int, str]] = field(default_factory=list)  # (version, event id)
    version: int = 0
    expired_sync_tokens: set[str] = field(default_factory=set)
    fail_next: dict[str, int] = field(default_factory=dict)  # "METHOD path-prefix" -> status
    calls: list[str] = field(default_factory=list)

    # ── helpers for tests ─────────────────────────────────────
    def issue_code(self, challenge: str) -> str:
        code = f"code-{uuid.uuid4().hex[:8]}"
        self.codes[code] = challenge
        return code

    def add_thread(self, thread_id: str, *messages: dict[str, Any]) -> None:
        self.threads[thread_id] = list(messages)

    def put_event(self, item: dict[str, Any]) -> None:
        self.version += 1
        item = {"kind": "calendar#event", "status": "confirmed", **item}
        item["etag"] = f'"{self.version}"'
        self.events[item["id"]] = item
        self.changes.append((self.version, item["id"]))

    def cancel_event(self, event_id: str) -> None:
        self.version += 1
        self.events[event_id] = {
            **self.events.get(event_id, {"id": event_id}),
            "status": "cancelled",
            "etag": f'"{self.version}"',
        }
        self.changes.append((self.version, event_id))

    def sent_mime(self, i: int = -1):
        raw = self.sent[i]["raw"]
        return message_from_bytes(
            base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4)), policy=policy.default
        )

    # ── transport ─────────────────────────────────────────────
    def handle(self, request: httpx.Request) -> httpx.Response:
        url = request.url
        key = f"{request.method} {url.host}{url.path}"
        self.calls.append(key)
        for prefix, status in list(self.fail_next.items()):
            if key.startswith(prefix):
                del self.fail_next[prefix]
                return httpx.Response(status, json={"error": {"message": "Backend Error"}})
        if url.host == "oauth2.googleapis.com" and url.path == "/token":
            return self._token(request)
        if url.host == "oauth2.googleapis.com" and url.path == "/revoke":
            token = parse_qs(request.content.decode())["token"][0]
            self.revoked.append(token)
            return httpx.Response(200, json={})
        scopes = self._auth(request)
        if scopes is None:
            return httpx.Response(401, json={"error": {"message": "Invalid Credentials"}})
        if url.host == "openidconnect.googleapis.com":
            return httpx.Response(200, json={"sub": self.sub, "email": self.email})
        if url.host == "gmail.googleapis.com":
            if GMAIL not in scopes and GMAIL_MODIFY not in scopes:
                return _insufficient()
            return self._gmail(request, scopes)
        if url.host == "www.googleapis.com" and url.path.startswith("/calendar/v3"):
            if CAL not in scopes:
                return _insufficient()
            return self._calendar(request)
        return httpx.Response(404, json={"error": {"message": f"unknown {key}"}})

    def _auth(self, request: httpx.Request) -> list[str] | None:
        header = request.headers.get("Authorization", "")
        return self.access_tokens.get(header.removeprefix("Bearer "))

    def _new_access(self, scopes: list[str]) -> str:
        token = f"ya29.{uuid.uuid4().hex}"
        self.access_tokens[token] = scopes
        return token

    def _token(self, request: httpx.Request) -> httpx.Response:
        form = {k: v[0] for k, v in parse_qs(request.content.decode()).items()}
        self.token_requests.append(form)
        if (
            form.get("client_id") != self.client_id
            or form.get("client_secret") != self.client_secret
        ):
            return httpx.Response(401, json={"error": "invalid_client"})
        if form["grant_type"] == "authorization_code":
            challenge = self.codes.pop(form.get("code", ""), None)
            verifier = form.get("code_verifier", "")
            expected = (
                base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
                .rstrip(b"=")
                .decode()
            )
            if challenge is None or challenge != expected:
                return httpx.Response(400, json={"error": "invalid_grant"})
            refresh = f"1//{uuid.uuid4().hex}"
            self.refresh_tokens.add(refresh)
            return httpx.Response(
                200,
                json={
                    "access_token": self._new_access(self.granted),
                    "refresh_token": refresh,
                    "expires_in": 3599,
                    "scope": " ".join(self.granted),
                    "token_type": "Bearer",
                },
            )
        if form["grant_type"] == "refresh_token":
            if form.get("refresh_token") not in self.refresh_tokens:
                return httpx.Response(400, json={"error": "invalid_grant"})
            return httpx.Response(
                200,
                json={
                    "access_token": self._new_access(self.granted),
                    "expires_in": 3599,
                    "scope": " ".join(self.granted),
                },
            )
        return httpx.Response(400, json={"error": "unsupported_grant_type"})

    def _history(self, tid: str) -> str:
        """Like Gmail's historyId: changes whenever the thread's messages or labels change."""
        state = [(m["id"], sorted(m["labelIds"])) for m in self.threads[tid]]
        return str(zlib.crc32(json.dumps(state).encode()))

    # ── Gmail ─────────────────────────────────────────────────
    def _gmail(self, request: httpx.Request, scopes: list[str]) -> httpx.Response:
        path = request.url.path.removeprefix("/gmail/v1/users/me")
        params = request.url.params
        if request.method == "GET" and path == "/threads":
            label = params.get("labelIds")
            ids = [
                tid
                for tid, msgs in self.threads.items()
                if label is None or any(label in m["labelIds"] for m in msgs)
            ]
            if "in:inbox" in (params.get("q") or ""):
                ids = [t for t in ids if any("INBOX" in m["labelIds"] for m in self.threads[t])]
            return httpx.Response(
                200, json={"threads": [{"id": t, "historyId": self._history(t)} for t in ids]}
            )
        if request.method == "POST" and path.endswith("/modify"):
            if GMAIL_MODIFY not in scopes:
                return _insufficient()
            tid = path.split("/")[2]
            body = json.loads(request.content)
            for m in self.threads.get(tid, []):
                labels = [x for x in m["labelIds"] if x not in body.get("removeLabelIds", [])]
                m["labelIds"] = labels + [x for x in body.get("addLabelIds", []) if x not in labels]
            return httpx.Response(200, json={"id": tid})
        if request.method == "GET" and path.startswith("/threads/"):
            tid = path.split("/")[2]
            if tid not in self.threads:
                return httpx.Response(
                    404, json={"error": {"message": "Requested entity was not found."}}
                )
            msgs = self.threads[tid]
            if params.get("format") == "metadata":
                wanted = set(params.get_list("metadataHeaders"))
                msgs = [
                    {
                        **m,
                        "payload": {
                            "headers": [h for h in m["payload"]["headers"] if h["name"] in wanted]
                        },
                    }
                    for m in msgs
                ]
            return httpx.Response(
                200, json={"id": tid, "historyId": self._history(tid), "messages": msgs}
            )
        if request.method == "GET" and path.startswith("/messages/"):
            parts = path.split("/")
            msg = next(
                (m for msgs in self.threads.values() for m in msgs if m["id"] == parts[2]), None
            )
            if msg is None:
                return httpx.Response(404, json={"error": {"message": "Not Found"}})
            if len(parts) == 5 and parts[3] == "attachments":
                data = parts[4].split("~", 1)[1]  # any fetch's id is accepted, like Gmail
                raw = base64.urlsafe_b64decode(data)
                return httpx.Response(
                    200, json={"size": len(raw), "data": base64.urlsafe_b64encode(raw).decode()}
                )
            # Like Gmail, attachment ids differ on every fetch.
            self.version += 1
            fresh = json.loads(json.dumps(msg))
            for part in fresh["payload"]["parts"]:
                aid = part.get("body", {}).get("attachmentId")
                if aid:
                    part["body"]["attachmentId"] = f"{self.version}~{aid.split('~', 1)[1]}"
            return httpx.Response(200, json=fresh)
        if request.method == "POST" and path == "/messages/send":
            if GMAIL_SEND not in scopes:
                return _insufficient()
            body = json.loads(request.content)
            self.sent.append(body)
            tid = body.get("threadId") or f"t-sent-{len(self.sent)}"
            return httpx.Response(200, json={"id": f"m-sent-{len(self.sent)}", "threadId": tid})
        return httpx.Response(404, json={"error": {"message": "unknown gmail call"}})

    # ── Calendar ──────────────────────────────────────────────
    def _calendar(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path.removeprefix("/calendar/v3/calendars/primary")
        params = request.url.params
        if request.method == "GET" and path == "/events":
            token = params.get("syncToken")
            if token in self.expired_sync_tokens:
                return httpx.Response(
                    410, json={"error": {"message": "Sync token is no longer valid"}}
                )
            if token:
                since = int(token.removeprefix("sync-"))
                ids = list(dict.fromkeys(eid for v, eid in self.changes if v > since))
                items = [self.events[i] for i in ids]
            else:
                # Like Google with showDeleted=false, singleEvents=false: cancelled instances
                # of recurring events are still listed; cancelled events themselves are not.
                items = [
                    e
                    for e in self.events.values()
                    if e.get("status") != "cancelled" or e.get("recurringEventId")
                ]
            return httpx.Response(
                200,
                json={
                    "timeZone": self.calendar_tz,
                    "items": items,
                    "nextSyncToken": f"sync-{self.version}",
                },
            )
        if request.method == "POST" and path == "/events":
            body = json.loads(request.content)
            eid = f"gev{uuid.uuid4().hex[:10]}"
            self.put_event({**_clean(body), "id": eid})
            return httpx.Response(200, json=self.events[eid])
        if path.startswith("/events/"):
            parts = path.split("/")
            eid = parts[2]
            if eid not in self.events or self.events[eid].get("status") == "cancelled":
                return httpx.Response(
                    410 if request.method == "DELETE" else 404,
                    json={"error": {"message": "Not Found"}},
                )
            if request.method == "PATCH":
                self.put_event({**self.events[eid], **_clean(json.loads(request.content))})
                return httpx.Response(200, json=self.events[eid])
            if request.method == "DELETE":
                self.cancel_event(eid)
                return httpx.Response(204)
            if request.method == "GET" and len(parts) > 3 and parts[3] == "instances":
                return httpx.Response(200, json={"items": self._instances(eid)})
        return httpx.Response(404, json={"error": {"message": "unknown calendar call"}})

    def _instances(self, eid: str) -> list[dict[str, Any]]:
        """Only what cancel_instance needs: instances carry their originalStartTime."""
        master = self.events[eid]
        inst_id = f"{eid}_inst"
        if inst_id not in self.events:
            self.put_event(
                {
                    "id": inst_id,
                    "recurringEventId": eid,
                    "originalStartTime": master["start"],
                    "start": master["start"],
                    "end": master["end"],
                }
            )
        return [self.events[inst_id]]


def _clean(body: dict[str, Any]) -> dict[str, Any]:
    """Drop the explicit nulls PATCH bodies use to clear date/dateTime."""
    out = dict(body)
    for key in ("start", "end"):
        if isinstance(out.get(key), dict):
            out[key] = {k: v for k, v in out[key].items() if v is not None}
    return out


def _insufficient() -> httpx.Response:
    return httpx.Response(
        403, json={"error": {"message": "Request had insufficient authentication scopes."}}
    )
