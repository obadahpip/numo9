"""Y-01-T36 — mobile tenant-isolation sweep, through the app's own way of calling the API.

Every endpoint the app calls (the committed manifest ``mobile/src/api/endpoints.manifest.json``,
which Jest keeps complete) is requested with the app's sign-in — first-party OAuth bearer token
of ``numo9-mobile`` (password grant), ``X-Client`` header, ``X-Numo9-Org`` — by the owner of Org 1
(also an employee of Org 1) with Org 2's real resource ids, on the verb the app uses:

- ``org2-path``           ``/api/v1/o/<Org 2>/…/<Org 2 id>`` (X-Numo9-Org: Org 2)        → 404
- ``org1-path+org2-ids``  ``/api/v1/o/<Org 1>/…/<Org 2 id>`` (X-Numo9-Org: Org 1)        → 404
- ``org2-header``         header-scoped (``/me/employee/*``, ``/mobile/home``…), Org 2  → 404
- ``org1-header+org2-ids`` header Org 1, Org 2 ids                                        → 404
- ``org2-owned``          user-level endpoints with an id (another person's device)      → 404
- ``org1-list``           Org 1's own lists / user-level reads: no Org 2 id or name in the answer
- ``removed-adviser``     a practice accountant of Org 2 whose practice membership was removed,
                          same token, every Org 2 URL                                      → 404

and, as the control that proves the ids and URLs are real, Org 2's own owner / employee get
something else than 404 on the same URLs. The run writes the sweep report (Markdown + JSON) to
``backend/reports/mobile-tenant-sweep.{md,json}`` (``NUMO9_MOBILE_SWEEP_REPORT_DIR``) — CI's
tenant-sweep job uploads it; attach it to the PR description.
"""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from django.urls import Resolver404, resolve

from tests.mobile_sweep_helpers import (
    MANIFEST,
    PARAM_RE,
    SAFE,
    SCOPES,
    Entry,
    MobileApp,
    Report,
    Row,
    code_of,
    control_order,
    fill,
    leaked,
    manifest,
    sweep_world,
)

pytestmark = [pytest.mark.django_db, pytest.mark.tenant_isolation]

ORG_PREFIX = "/api/v1/o/{org}/"
DUMMY_ID = "6f1c2a9e-0000-4000-8000-0000000000aa"


def dummy_ids(entry: Entry) -> dict[str, str]:
    return dict.fromkeys(entry.kinds, DUMMY_ID)


# ---- the manifest itself ----------------------------------------------------------------------


def test_manifest_entries_are_well_formed_and_mounted() -> None:
    entries = manifest()
    assert len(entries) >= 100, MANIFEST
    seen: set[tuple[str, str]] = set()
    for e in entries:
        assert (e.method, e.path) not in seen, f"duplicate {e.label}"
        seen.add((e.method, e.path))
        assert e.method in ("GET", "POST", "PUT", "PATCH", "DELETE"), e.label
        assert e.scope in SCOPES, e.label
        assert (e.scope == "org") == e.path.startswith(ORG_PREFIX), f"scope of {e.label}"
        params = set(PARAM_RE.findall(e.path)) - {"org"}
        assert params == set(e.ids), f"{e.label}: every path parameter needs an ids entry"
        url = fill(e, DUMMY_ID, dummy_ids(e)).split("?", 1)[0]
        try:
            match = resolve(url)
        except Resolver404:
            pytest.fail(f"{e.label} is not mounted in the project URLconf")
        view = getattr(match.func, "cls", None) or getattr(match.func, "view_class", None)
        if view is not None and e.scope != "public":
            assert hasattr(view, e.method.lower()), f"{e.label}: the view has no {e.method}"


# ---- the sweep --------------------------------------------------------------------------------


def ghost_ids(ids: dict[str, str]) -> dict[str, str]:
    """The same kinds, ids of nothing (random UUIDs)."""
    return {kind: str(uuid.uuid4()) for kind in ids}


def _refused(
    report: Report,
    app: MobileApp,
    who: str,
    check: str,
    e: Entry,
    *,
    path_org: str | None,
    header_org: str | None,
    ids: dict[str, str],
    ghost_org: str | None = None,
) -> None:
    """The request with Org 2's ids must be refused (404/405) EXACTLY like the same request for
    a record that does not exist (``ghost_org`` / random ids): same status, same error code — so
    the answer never tells that Org 2's record exists."""
    url = fill(e, path_org, ids)
    answer = app.send(e.method, url, e.body, org=header_org)
    ghost_path_org = ghost_org if (ghost_org and path_org) else path_org
    ghost_header = ghost_org if (ghost_org and header_org) else header_org
    ghost = app.send(e.method, fill(e, ghost_path_org, ghost_ids(ids)), e.body, org=ghost_header)
    same = (answer.status_code, code_of(answer)) == (ghost.status_code, code_of(ghost))
    ok = answer.status_code in SAFE and same
    note = (
        ""
        if ok
        else f"code {code_of(answer)!r}; a missing record: {ghost.status_code} {code_of(ghost)!r}"
    )
    report.add(Row(who, check, e.method, e.path, url, answer.status_code, "404", ok, note))


def _attacker_checks(w: dict[str, Any], report: Report) -> None:
    app: MobileApp = w["app_attacker"]
    org1, org2 = str(w["org1_org"].public_id), str(w["org2"].public_id)
    nowhere = str(uuid.uuid4())  # an organisation that does not exist
    ids, secrets = w["ids"], w["secrets"]
    for e in manifest():
        if e.scope == "public":
            report.add(
                Row(
                    "attacker",
                    "n/a",
                    e.method,
                    e.path,
                    e.path,
                    0,
                    "sign-in",
                    True,
                    "no organisation data (sign-in / token revocation)",
                )
            )
            continue
        if e.scope == "org":
            _refused(
                report,
                app,
                "attacker",
                "org2-path",
                e,
                path_org=org2,
                header_org=org2,
                ids=ids,
                ghost_org=nowhere,
            )
            if e.ids:
                _refused(
                    report,
                    app,
                    "attacker",
                    "org1-path+org2-ids",
                    e,
                    path_org=org1,
                    header_org=org1,
                    ids=ids,
                )
            elif e.query:  # an Org 2 id in the query of Org 1's list: refused or nothing of Org 2
                url = fill(e, org1, ids)
                answer = app.send(e.method, url, e.body, org=org1)
                bad = leaked(answer, secrets)
                ok = answer.status_code in SAFE or (answer.status_code < 500 and not bad)
                report.add(
                    Row(
                        "attacker",
                        "org1-path+org2-query",
                        e.method,
                        e.path,
                        url,
                        answer.status_code,
                        "404 or no Org 2 data",
                        ok,
                        ", ".join(bad),
                    )
                )
            elif e.method == "GET":
                _no_leak(report, app, e, fill(e, org1, ids), org1, secrets)
        elif e.scope == "header":
            _refused(
                report,
                app,
                "attacker",
                "org2-header",
                e,
                path_org=None,
                header_org=org2,
                ids=ids,
                ghost_org=nowhere,
            )
            if e.kinds:
                _refused(
                    report,
                    app,
                    "attacker",
                    "org1-header+org2-ids",
                    e,
                    path_org=None,
                    header_org=org1,
                    ids=ids,
                )
            elif e.method == "GET":
                _no_leak(report, app, e, fill(e, None, ids), org1, secrets)
        elif e.kinds:  # user-level: another person's record (a device)
            _refused(
                report, app, "attacker", "org2-owned", e, path_org=None, header_org=org1, ids=ids
            )
        elif e.method == "GET":
            _no_leak(report, app, e, fill(e, None, ids), org1, secrets)


def _no_leak(
    report: Report, app: MobileApp, e: Entry, url: str, org: str, secrets: set[str]
) -> None:
    answer = app.send(e.method, url, org=org)
    bad = leaked(answer, secrets)
    ok = answer.status_code < 500 and not bad
    report.add(
        Row(
            "attacker",
            "org1-list",
            e.method,
            e.path,
            url,
            answer.status_code,
            "no Org 2 data",
            ok,
            ", ".join(bad),
        )
    )


def _controls(w: dict[str, Any], report: Report) -> None:
    """Org 2's own people reach the same URLs: the ids and URLs of the sweep are real. A record
    is "found" when the answer differs from the answer for a record that does not exist (a
    200/201/400/409…, or a 404 that names it: "the PDF of this pay stub isn't ready yet")."""
    org2, ids = str(w["org2"].public_id), w["ids"]
    entries = [e for e in manifest() if e.ids and e.scope != "public"]
    for e in control_order(entries):
        # employee self-service: /me/employee/* and the organisation's /o/{org}/me/* (uploads)
        employee = e.path.startswith("/api/v1/me/employee/") or e.path.startswith(
            "/api/v1/o/{org}/me/"
        )
        who = "org2-employee" if employee else "org2-owner"
        app: MobileApp = w["app_employee2"] if employee else w["app_owner2"]
        path_org = org2 if e.scope == "org" else None
        url = fill(e, path_org, ids)
        answer = app.send(e.method, url, e.body, org=org2)
        ghost = app.send(e.method, fill(e, path_org, ghost_ids(ids)), e.body, org=org2)
        found = (answer.status_code, code_of(answer)) != (ghost.status_code, code_of(ghost))
        report.add(
            Row(
                who,
                "control (own ids)",
                e.method,
                e.path,
                url,
                answer.status_code,
                "differs from a missing record",
                found,
                code_of(answer),
            )
        )


def _removed_adviser(w: dict[str, Any], report: Report) -> None:
    """A practice accountant of Org 2 signed in on the app, then removed from the practice."""
    org2, ids = str(w["org2"].public_id), w["ids"]
    app = MobileApp(w["adviser2"], active_org=w["org2"])
    probe = f"/api/v1/o/{org2}/invoices/{ids['invoice']}"
    before = app.send("GET", probe)
    report.add(
        Row(
            "adviser (assigned)",
            "access before removal",
            "GET",
            "/api/v1/o/{org}/invoices/{public_id}",
            probe,
            before.status_code,
            "200",
            before.status_code == 200,
        )
    )
    w["adviser2_member"].delete()
    nowhere = str(uuid.uuid4())
    for e in manifest():
        if e.scope not in ("org", "header") or e.path.startswith("/api/v1/me/employee"):
            continue
        _refused(
            report,
            app,
            "adviser (removed)",
            "removed-practice-member",
            e,
            path_org=org2 if e.scope == "org" else None,
            header_org=org2,
            ids=ids,
            ghost_org=nowhere,
        )


@pytest.mark.usefixtures("s3")
def test_mobile_tenant_sweep_through_the_app_client() -> None:
    w = sweep_world()
    kinds = {k for e in manifest() for k in e.kinds}
    missing = sorted(kinds - set(w["ids"]))
    assert not missing, f"the sweep world has no Org 2 row for: {missing}"

    report = Report("mobile-tenant-sweep")
    _attacker_checks(w, report)
    _controls(w, report)
    _removed_adviser(w, report)
    md, _json = report.write(
        "Mobile tenant-isolation sweep (Y-01-T36)",
        "Org 1's owner (also an Org 1 employee) signed in exactly as the app does — OAuth bearer "
        "token of `numo9-mobile` (password grant), `X-Client: numo9-mobile/1.0.0 (ios)`, "
        "`X-Numo9-Org` — requests every endpoint of the app's manifest with Org 2's real ids on "
        "the verb the app uses. Controls: Org 2's own owner/employee on the same URLs. Last: an "
        "Org 2 practice accountant removed from the practice mid-session.",
    )
    failures = "\n".join(
        f"{r.who} {r.check} {r.method} {r.url} → {r.status} (expected {r.expected}) {r.note}"
        for r in report.failures
    )
    assert not report.failures, f"{len(report.failures)} failing (report: {md})\n{failures}"
    isolation = [r for r in report.rows if r.expected == "404"]
    assert len(isolation) >= 150 and all(r.status in SAFE for r in isolation)


def test_report_names_every_manifest_entry(tmp_path: Any, monkeypatch: Any) -> None:
    """The report writer lists each row and the 404 percentage (no database needed)."""
    from tests import mobile_sweep_helpers as helpers

    monkeypatch.setattr(helpers, "REPORT_DIR", tmp_path)
    report = Report("unit")
    e = manifest()[0]
    report.add(Row("attacker", "org2-path", e.method, e.path, e.path, 404, "404", True))
    report.add(Row("attacker", "org2-path", "GET", "/x", "/x", 200, "404", False))
    md, js = report.write("Unit")
    text = md.read_text()
    assert "(**50.0 %**)" in text and "| FAIL |" in text and f"`{e.path}`" in text
    assert '"isolation_404": 1' in js.read_text()
