"""P-06-T09 — the ``provider-stub`` service: the sandbox engine over HTTP (stdlib server, no
Django). Integration: the compose command started as a process answers ``/health`` 200 (the
compose healthcheck command run against it); the JSON API drives the state machine."""

from __future__ import annotations

import json
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
import yaml

from numo9.taxproviders.stubserver import StubHTTPServer, serve

BACKEND = Path(__file__).resolve().parent.parent
COMPOSE = BACKEND.parent / "docker-compose.dev.yml"
TOKEN = "test-token"  # noqa: S105 (test fixture)


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def call(base: str, method: str, path: str, body: Any = None, **headers: str) -> tuple[int, Any]:
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(base + path, data=data, method=method)  # noqa: S310
    request.add_header("Content-Type", "application/json")
    for name, value in headers.items():
        request.add_header(name.replace("_", "-"), value)
    try:
        with urllib.request.urlopen(request, timeout=5) as response:  # noqa: S310
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read())


@pytest.fixture
def server() -> Iterator[tuple[StubHTTPServer, str]]:
    running = serve("127.0.0.1", 0, token=TOKEN)
    yield running, f"http://127.0.0.1:{running.server_address[1]}"
    running.shutdown()
    running.server_close()


def test_compose_service_is_declared_with_a_healthcheck() -> None:
    config = yaml.safe_load(COMPOSE.read_text(encoding="utf-8"))
    service = config["services"]["provider-stub"]
    assert service["command"][:3] == ["python", "-m", "numo9.taxproviders.stubserver"]
    assert "/health" in " ".join(service["healthcheck"]["test"])
    assert config["x-dev-env"]["NUMO9_TAXPAY_STUB_URL"] == "http://provider-stub:8090"


def test_compose_command_process_health_200() -> None:
    config = yaml.safe_load(COMPOSE.read_text(encoding="utf-8"))
    service = config["services"]["provider-stub"]
    port = free_port()
    command = [sys.executable, *service["command"][1:-1], str(port)]
    command[command.index("0.0.0.0")] = "127.0.0.1"  # noqa: S104 (compose binds all interfaces)
    process = subprocess.Popen(command, cwd=BACKEND, stdout=subprocess.PIPE)  # noqa: S603
    try:
        status = 0
        for _ in range(50):
            try:
                status, body = call(f"http://127.0.0.1:{port}", "GET", "/health")
                break
            except OSError:
                time.sleep(0.1)
        assert (status, body) == (200, {"provider": "stub_http", "status": "ok"})
        healthcheck = service["healthcheck"]["test"][1:]
        healthcheck[0] = sys.executable
        healthcheck[-1] = healthcheck[-1].replace("8090", str(port))
        assert subprocess.run(healthcheck, check=False).returncode == 0  # noqa: S603
    finally:
        process.terminate()
        process.wait(timeout=5)


def test_api_drives_the_state_machine(server: tuple[StubHTTPServer, str]) -> None:
    _running, base = server
    auth = {"Authorization": f"Bearer {TOKEN}"}
    assert call(base, "GET", "/v1/payments/STUB-X")[0] == 401
    body = {
        "organisation": "org-1",
        "obligation_id": "o1",
        "amount_cents": 123456,
        "request_hash": "h",
    }
    code, first = call(base, "POST", "/v1/payments", body, Idempotency_Key="k1", **auth)
    assert (code, first["status"], first["amount_cents"]) == (201, "pending", 123456)
    code, again = call(base, "POST", "/v1/payments", body, Idempotency_Key="k1", **auth)
    assert (code, again["ref"]) == (200, first["ref"])
    code, _err = call(
        base,
        "POST",
        "/v1/payments",
        {**body, "request_hash": "other"},
        Idempotency_Key="k1",
        **auth,
    )
    assert code == 409
    assert call(base, "POST", "/v1/payments", body, **auth)[0] == 400  # no key
    code, status = call(base, "GET", f"/v1/payments/{first['ref']}", **auth)
    assert (code, status["status"]) == (200, "accepted") and status["confirmation_no"]
    assert call(base, "GET", "/v1/payments/STUB-NOPE", **auth)[0] == 404
    code, quote = call(
        base, "POST", "/v1/quotes", {"organisation": "org-1", "amount_cents": 5}, **auth
    )
    assert (code, quote["fee_cents"]) == (200, 0)


def test_controls_force_cancel_and_outage(server: tuple[StubHTTPServer, str]) -> None:
    _running, base = server
    auth = {"Authorization": f"Bearer {TOKEN}"}
    control = {"organisation": "org-2", "forced_outcome": "pending", "fail_on_nth": 3}
    assert call(base, "POST", "/v1/control", control, **auth)[0] == 200
    body = {"organisation": "org-2", "amount_cents": 100, "request_hash": "h"}
    _c, one = call(base, "POST", "/v1/payments", body, Idempotency_Key="a", **auth)
    _c, two = call(base, "POST", "/v1/payments", body, Idempotency_Key="b", **auth)
    assert call(base, "GET", f"/v1/payments/{one['ref']}", **auth)[1]["status"] == "pending"
    assert call(base, "POST", "/v1/payments", body, Idempotency_Key="c", **auth)[0] == 503
    code, cancelled = call(base, "POST", f"/v1/payments/{one['ref']}/cancel", {}, **auth)
    assert (code, cancelled["cancelled"], cancelled["status"]) == (200, True, "voided")
    code, forced = call(
        base, "POST", f"/v1/payments/{two['ref']}/force", {"outcome": "fail"}, **auth
    )
    assert (code, forced["status"]) == (200, "rejected")
    code, refused = call(base, "POST", f"/v1/payments/{two['ref']}/cancel", {}, **auth)
    assert (code, refused["cancelled"]) == (200, False)
