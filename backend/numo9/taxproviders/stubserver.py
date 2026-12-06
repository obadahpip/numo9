"""The sandbox provider over HTTP (P-06-T09) — the ``provider-stub`` service of the dev stack.

A tiny JSON API in front of the same engine as the in-process stub
(``numo9.taxproviders.stub_engine``, records in memory), so the HTTP client path of the adapters
(``numo9.taxproviders.adapters.http``, P-06-T10) is exercised end to end without any real
provider. Standard library only — no Django, no database::

    python -m numo9.taxproviders.stubserver --host 0.0.0.0 --port 8090

Routes (JSON in and out; ``Authorization: Bearer <PROVIDER_STUB_TOKEN>`` when the variable is
set; ``Idempotency-Key`` header on payment creation):

- ``GET /health`` → ``200 {"status": "ok", "provider": "stub_http"}`` (no token needed);
- ``POST /v1/quotes`` ``{"organisation", "amount_cents"}`` → the quote;
- ``POST /v1/payments`` ``{"organisation", "obligation_id", "amount_cents", "request_hash"}``
  → ``201`` new / ``200`` replay of the same key; ``409`` the key with another request;
  ``400`` no key or a bad amount; ``503`` the forced outage (``fail_on_nth``);
- ``GET /v1/payments/<ref>`` → the payment (its status moves on like the in-process stub);
- ``POST /v1/payments/<ref>/cancel`` → ``{"cancelled", "status", "reason"}``;
- ``POST /v1/payments/<ref>/force`` ``{"outcome"}`` and ``POST /v1/control`` ``{"organisation"?,
  "delay_seconds", "forced_outcome", "fail_on_nth", "fee_cents", "refuse_cancel"}`` — demo
  controls.

Unknown references answer 404. Payments are forgotten when the process stops (it is a sandbox).
"""

from __future__ import annotations

import argparse
import datetime as dt
import hmac
import json
import os
import re
import threading
from dataclasses import asdict, replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from .stub_engine import Controls, MemoryStore, StubEngine, StubError, StubRecord

TOKEN_ENV = "PROVIDER_STUB_TOKEN"  # noqa: S105 — the variable name, not a secret
_PAYMENT = re.compile(r"^/v1/payments/(?P<ref>[A-Z0-9-]{1,40})(?P<action>/cancel|/force)?$")


def _now() -> dt.datetime:
    return dt.datetime.now(dt.UTC)


def record_json(record: StubRecord) -> dict[str, Any]:
    data = asdict(record)
    data["created_at"] = record.created_at.isoformat()
    data["final_at"] = record.final_at.isoformat() if record.final_at else None
    data["status"] = record.raw_status
    return data


class StubHTTPServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address: tuple[str, int], token: str = "") -> None:
        super().__init__(address, StubHandler)
        self.store = MemoryStore()
        self.engine = StubEngine(self.store)
        self.token = token
        self.lock = threading.Lock()


class StubHandler(BaseHTTPRequestHandler):
    server: StubHTTPServer
    server_version = "Numo9ProviderStub/1.0"

    def log_message(self, format: str, *args: Any) -> None:  # quiet: no request bodies logged
        return

    # ---- plumbing ------------------------------------------------------------------------

    def _send(self, code: int, body: dict[str, Any]) -> None:
        data = json.dumps(body, sort_keys=True).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _body(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length") or 0)
        if not length:
            return {}
        parsed = json.loads(self.rfile.read(length) or b"{}")
        return parsed if isinstance(parsed, dict) else {}

    def _authorised(self) -> bool:
        if not self.server.token:
            return True
        given = self.headers.get("Authorization", "")
        return hmac.compare_digest(given, f"Bearer {self.server.token}")

    def _error(self, error: StubError) -> None:
        code = {"unavailable": 503, "unknown_ref": 404, "conflict": 409}.get(error.kind, 400)
        self._send(code, {"error": error.kind, "message": str(error)})

    # ---- routes --------------------------------------------------------------------------

    def do_GET(self) -> None:
        if self.path == "/health":
            self._send(200, {"status": "ok", "provider": "stub_http"})
            return
        if not self._authorised():
            self._send(401, {"error": "unauthorised"})
            return
        match = _PAYMENT.match(self.path)
        if match is None or match.group("action"):
            self._send(404, {"error": "not_found"})
            return
        try:
            with self.server.lock:
                record = self.server.engine.status(match.group("ref"), _now())
        except StubError as error:
            self._error(error)
            return
        self._send(200, record_json(record))

    def do_POST(self) -> None:
        if not self._authorised():
            self._send(401, {"error": "unauthorised"})
            return
        try:
            body = self._body()
        except (ValueError, UnicodeDecodeError):
            self._send(400, {"error": "bad_request", "message": "invalid JSON"})
            return
        try:
            with self.server.lock:
                self._post(body)
        except StubError as error:
            self._error(error)
        except (KeyError, TypeError, ValueError) as error:
            self._send(400, {"error": "bad_request", "message": str(error)})

    def _post(self, body: dict[str, Any]) -> None:
        engine, now = self.server.engine, _now()
        if self.path == "/v1/quotes":
            organisation = str(body["organisation"])
            self._send(200, engine.quote(organisation, int(body["amount_cents"]), now.date()))
            return
        if self.path == "/v1/payments":
            organisation = str(body["organisation"])
            key = self.headers.get("Idempotency-Key", "")
            existed = engine.store.by_key(organisation, key) is not None if key else False
            record = engine.initiate(
                organisation,
                key,
                str(body.get("request_hash", "")),
                int(body["amount_cents"]),
                now,
                obligation_id=str(body.get("obligation_id", "")),
            )
            self._send(200 if existed else 201, record_json(record))
            return
        if self.path == "/v1/control":
            self._control(body)
            return
        match = _PAYMENT.match(self.path)
        if match is None or not match.group("action"):
            self._send(404, {"error": "not_found"})
            return
        ref = match.group("ref")
        if match.group("action") == "/cancel":
            record, cancelled, reason = engine.cancel(ref, now)
            self._send(200, {"cancelled": cancelled, "status": record.raw_status, "reason": reason})
            return
        record = engine.force(ref, str(body["outcome"]), now)
        self._send(200, record_json(record))

    def _control(self, body: dict[str, Any]) -> None:
        store = self.server.store
        organisation = body.get("organisation")
        current = store.controls(str(organisation)) if organisation else store.default_controls
        fields: dict[str, Any] = {
            name: body[name]
            for name in ("delay_seconds", "forced_outcome", "fail_on_nth", "fee_cents")
            if name in body
        }
        if "refuse_cancel" in body:
            fields["refuse_cancel"] = bool(body["refuse_cancel"])
        controls: Controls = replace(current, **fields)
        if organisation:
            store.per_org[str(organisation)] = controls
        else:
            store.default_controls = controls
        self._send(200, asdict(controls))


def serve(host: str = "127.0.0.1", port: int = 8090, token: str = "") -> StubHTTPServer:
    """A started server (in a daemon thread) — tests and the command use it."""
    server = StubHTTPServer((host, port), token)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Numo9 sandbox tax-payment provider (HTTP).")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8090)
    args = parser.parse_args(argv)
    server = StubHTTPServer((args.host, args.port), os.environ.get(TOKEN_ENV, ""))
    print(f"provider-stub listening on {args.host}:{args.port}", flush=True)  # noqa: T201
    try:
        server.serve_forever()
    except KeyboardInterrupt:  # pragma: no cover - interactive stop
        pass
    finally:
        server.server_close()


if __name__ == "__main__":  # pragma: no cover
    main()
