"""The mobile tenant sweep's world and request machinery (Y-01-T36, Y-01-T37).

The endpoint list is the app's own manifest, ``mobile/src/api/endpoints.manifest.json`` (every
path the app calls, with its method; Jest fails when the app calls a path that is not in it).
Requests are sent EXACTLY as the app sends them (``mobile/src/api/transport.ts``): an OAuth access
token of the first-party client ``numo9-mobile`` from ``POST /oauth/token/`` (password grant) as
``Authorization: Bearer``, ``X-Client: numo9-mobile/<version> (<platform>)``, ``X-Numo9-Org`` = the
active organisation (only when the URL names none or the same one), an ``Idempotency-Key`` on
writes, an ``X-Request-ID``.

``sweep_world()`` builds Org 2 with a real row of every resource kind the manifest names (its
owner, an employee with pay stubs, T4 slips, leave, claims and time, a practice adviser) and
Org 1 with its own owner — who is also an employee of Org 1, so ``/me/employee/*`` answers for
him in his own organisation.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import re
import uuid
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

from allauth.account.models import EmailAddress
from django.conf import settings
from django.test import Client

from numo9.accounts.models import User
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation, OrganisationMember, OrganisationRole
from tests.auth_helpers import PASSWORD
from tests.mobile_helpers import IPHONE, X_CLIENT_IOS, tokens

REPO = Path(settings.BASE_DIR).resolve().parent  # BASE_DIR is backend/
MANIFEST = REPO / "mobile" / "src" / "api" / "endpoints.manifest.json"
#: Where the sweep report is written (CI uploads it; attach it to the PR description).
REPORT_DIR = Path(
    os.environ.get("NUMO9_MOBILE_SWEEP_REPORT_DIR", str(REPO / "backend" / "reports"))
)
SCOPES = ("public", "user", "header", "org")
PARAM_RE = re.compile(r"\{([a-z_]+)\}")
#: 404 is the answer; 405 (the view has no such verb) reveals nothing either.
SAFE = frozenset({404, 405})


@dataclass(frozen=True)
class Entry:
    method: str
    path: str
    scope: str
    ids: dict[str, str] = field(default_factory=dict)
    query: dict[str, str] = field(default_factory=dict)
    body: dict[str, Any] | None = None

    @property
    def label(self) -> str:
        return f"{self.method} {self.path}"

    @property
    def kinds(self) -> set[str]:
        values = [*self.ids.values(), *self.query.values()]
        return {v for v in values if not v.startswith("=")}


def manifest() -> list[Entry]:
    data = json.loads(MANIFEST.read_text(encoding="utf-8"))
    return [
        Entry(
            method=e["method"],
            path=e["path"],
            scope=e["scope"],
            ids=dict(e.get("ids", {})),
            query=dict(e.get("query", {})),
            body=e.get("body"),
        )
        for e in data["endpoints"]
    ]


def fill(entry: Entry, org: str | None, ids: dict[str, str]) -> str:
    """The concrete URL: ``{org}`` and every id parameter filled, the query appended."""

    def value(spec: str) -> str:
        return spec[1:] if spec.startswith("=") else ids[spec]

    def replace(match: re.Match[str]) -> str:
        name = match[1]
        if name == "org":
            assert org is not None, entry.label
            return org
        return value(entry.ids[name])

    path = PARAM_RE.sub(replace, entry.path)
    if entry.query:
        path += "?" + urlencode({k: value(v) for k, v in entry.query.items()})
    return path


class MobileApp:
    """The app: bearer token of the first-party client, X-Client, X-Numo9-Org like transport.ts."""

    ORG_PATH = re.compile(r"^/(?:api/v\d+/)?o/([^/]+)(?:/|$)")

    def __init__(self, user: User, *, active_org: Organisation | None = None) -> None:
        self.user = user
        self.token = tokens(user.email)["access_token"]
        self.active_org = str(active_org.public_id) if active_org else None
        self.client = Client(enforce_csrf_checks=True, raise_request_exception=False)

    def headers(self, method: str, path: str, org: str | None) -> dict[str, str]:
        headers = {
            "HTTP_AUTHORIZATION": f"Bearer {self.token}",
            "HTTP_X_CLIENT": X_CLIENT_IOS,
            "HTTP_X_REQUEST_ID": f"mob-{uuid.uuid4().hex[:16]}",
        }
        if method in ("POST", "PUT", "PATCH", "DELETE"):
            headers["HTTP_IDEMPOTENCY_KEY"] = str(uuid.uuid4())
        in_path = self.ORG_PATH.match(path.split("?", 1)[0])
        active = org if org is not None else self.active_org
        if active and (in_path is None or in_path[1] == active):
            headers["HTTP_X_NUMO9_ORG"] = active
        return headers

    def send(self, method: str, path: str, body: Any = None, *, org: str | None = None) -> Any:
        """``org``: the active organisation of this request (X-Numo9-Org), default the app's."""
        headers = self.headers(method, path, org)
        if method == "GET":
            return self.client.get(path, **headers)  # type: ignore[arg-type]
        return getattr(self.client, method.lower())(
            path,
            json.dumps(body if body is not None else {}),
            content_type="application/json",
            **headers,
        )


def app_user(email: str, name: str) -> User:
    """A user who can sign in with the app (password, verified email)."""
    user = User.objects.create_user(email=email, password=PASSWORD, name=name)
    EmailAddress.objects.create(user=user, email=email, verified=True, primary=True)
    return user


def can_sign_in(user: User) -> User:
    user.set_password(PASSWORD)
    user.save()
    EmailAddress.objects.get_or_create(
        user=user, email=user.email, defaults={"verified": True, "primary": True}
    )
    return user


# ---- the world --------------------------------------------------------------------------------


def _org1(name: str = "Sweep Org One Ltd.") -> dict[str, Any]:
    """Org 1: its owner, who is also an employee of Org 1 (so /me/employee answers for him)."""
    from numo9.people.lifecycle import activate
    from tests.people_helpers import link_user, worker

    org = Organisation.objects.create(name=name)
    owner = app_user("attacker@org-one.example", "Alex Attacker")
    OrganisationMember.objects.create(organisation=org, user=owner, role=OrganisationRole.OWNER)
    row = worker(org, legal_first_name="Alex", legal_last_name="Attacker")
    with org_context(org):
        if row.status == "draft":
            activate(row)
        link_user(row, owner)
    return {"org": org, "owner": owner, "worker": row}


def _adviser(org: Organisation) -> dict[str, Any]:
    """A practice accountant assigned to the organisation (staff of the assignment)."""
    from numo9.tenancy.models import Practice, PracticeAssignment, PracticeMember

    practice = Practice.objects.create(name="North Star CPA")
    assignment = PracticeAssignment.objects.create(practice=practice, organisation=org)
    adviser = app_user("sam@northstar.example", "Sam Patel")
    member = PracticeMember.objects.create(practice=practice, user=adviser, role="accountant")
    assignment.assigned_staff.add(member)
    return {"adviser2": adviser, "adviser2_member": member}


def employee_records(app: MobileApp, t: dict[str, Any]) -> dict[str, str]:
    """Leave request, expense claim and time entry of the Org 2 employee, made through the app."""
    from tests.me_helpers import claim_payload

    base = "/api/v1/me/employee"
    leave = app.send(
        "POST",
        f"{base}/leave/requests",
        {
            "policy": str(t["vacation"].public_id),
            "start_date": "2026-12-28",
            "end_date": "2026-12-29",
        },
    )
    assert leave.status_code == 201, leave.content[:300]
    claim = app.send("POST", f"{base}/claims", claim_payload(t, title="Taxi Org 2 secret"))
    assert claim.status_code == 201, claim.content[:300]
    time = app.send(
        "POST",
        f"{base}/timesheets",
        {"project": str(t["project"].public_id), "date": "2026-11-23", "duration": "1:00"},
    )
    assert time.status_code == 201, time.content[:300]
    return {
        "leave_request": leave.json()["id"],
        "my_claim": claim.json()["id"],
        "expense_claim": claim.json()["id"],  # the owner's approvals see the same claim
        "time_entry": time.json()["id"],
    }


def _bill(org: Organisation, supplier: Any) -> Any:
    from numo9.purchases.models import Bill

    with org_context(org):
        made = Bill(
            organisation=org,
            contact=supplier,
            date=dt.date(2026, 11, 2),
            due_date=dt.date(2026, 12, 2),
            supplier_invoice_no="ORG2-SECRET-77",
            tax_mode="no_tax",
        )
        made.save()
    return made


def _bank(org: Organisation, owner: User) -> tuple[Any, Any]:
    from decimal import Decimal

    from numo9.banking.models import CashControlPolicy
    from numo9.banking.services import create_bank_account
    from numo9.banking.transactions import MoneyLine, MoneySpec, record_bank_transaction
    from numo9.ledger.models import Account

    bank = create_bank_account(org, type="chequing", display_name="Org Two Chequing")
    with org_context(org):
        CashControlPolicy.objects.filter(account_type__in=["chequing", "savings"]).update(
            standard_action="allow", adviser_action="allow"
        )
        target = Account.objects.filter(subtype="revenue").order_by("code").first()
    assert target is not None
    txn = record_bank_transaction(
        MoneySpec(
            "receive",
            bank,
            dt.date(2026, 11, 3),
            [MoneyLine(target, Decimal("250.00"))],
            reference="ORG2-DEPOSIT",
            tax_mode="no_tax",
        ),
        user=owner,
    )
    return bank, txn


def _upload_session(app: MobileApp) -> str:
    import hashlib

    from tests.files_helpers import PDF

    answer = app.send(
        "POST",
        "/api/v1/documents/upload-sessions",
        {
            "filename": "org2-receipt.pdf",
            "content_type": "application/pdf",
            "size": len(PDF),
            "sha256": hashlib.sha256(PDF).hexdigest(),
            "idempotency_key": "org2-sweep-1",
        },
    )
    assert answer.status_code == 201, answer.content[:300]
    return str(answer.json()["id"])


def _revised_invoice(org: Organisation, owner: User, customer: Any) -> Any:
    """An approved invoice revised once (101 → 101-1), so revision 1 and its diff exist."""
    from decimal import Decimal

    from numo9.ledger.models import Account
    from numo9.sales.posting import approve
    from numo9.sales.revise import revise
    from numo9.sales.revisions import build_revision
    from tests.sales_helpers import draft

    with org_context(org):
        revenue = Account.objects.filter(subtype="revenue").order_by("code").first()
    books = {"org": org, "revenue": revenue, "customers": {"ON": customer}}
    invoice = approve(draft(books, [("10", "100.00", "")]), owner)
    with org_context(org):
        invoice.refresh_from_db()
        opened = build_revision(invoice)
    opened.lines[0]["quantity"] = Decimal("9")
    opened.reason = "Org 2 revision"
    revise(invoice, opened, owner)
    return invoice


def _captured(org: Organisation) -> Any:
    """A capture item read from a real PDF in the files bucket (so its page 1 renders)."""
    from numo9.capture import pipeline, providers
    from numo9.capture.providers.fixture import FixtureProvider
    from tests.capture_helpers import document, result_of

    data = (Path(__file__).parent / "fixtures" / "capture" / "01-invoice-en.pdf").read_bytes()
    provider = providers.get("fixture")
    assert isinstance(provider, FixtureProvider)
    provider.prepare(data, result_of("Org Two Hardware", "Total 56.50"))
    item = document(org, "org2-invoice.pdf", data, store=True)
    with org_context(org):
        return pipeline.run(pipeline.job_for(item))


def _notification(org: Organisation, user: User) -> Any:
    from numo9.notifications.models import Notification
    from numo9.tenancy.sweep import make_row

    with org_context(org):
        row = make_row(Notification, org)
        if hasattr(row, "recipient_id"):
            row.recipient = user  # type: ignore[attr-defined]
            row.save()
    return row


def sweep_world() -> dict[str, Any]:
    """Org 2 with one real row of every kind the manifest names; Org 1 and its owner."""
    from numo9.items.models import Item
    from numo9.tenancy.sweep import SWEEP_FACTORIES, make_row
    from tests.contact_helpers import contact
    from tests.finance_helpers import car_loan
    from tests.me_helpers import self_service_org
    from tests.taxpayment_helpers import obligation, payment

    t = self_service_org()
    org2: Organisation = t["org"]
    owner2 = can_sign_in(t["owner"])
    employee2 = can_sign_in(t["u_maya"])
    w: dict[str, Any] = {"t": t, "org2": org2, "owner2": owner2, "employee2": employee2}
    w.update({f"org1_{k}": v for k, v in _org1().items()})
    w.update(_adviser(org2))

    w["app_owner2"] = MobileApp(owner2, active_org=org2)
    w["app_employee2"] = MobileApp(employee2, active_org=org2)
    w["app_attacker"] = MobileApp(w["org1_owner"], active_org=w["org1_org"])

    ids: dict[str, str] = {"pay_stub": stub_id(t), "slip": str(t["issue_maya"].public_id)}
    ids.update(employee_records(w["app_employee2"], t))
    # Y-03-T11: the Org 2 employee's own upload (leave attachment, /o/{org}/me/uploads/…)
    from tests.request_helpers import document

    ids["my_upload"] = str(document(org2, "leave-note.pdf", by=t["u_maya"]).public_id)
    customer = contact(org2, "Org Two Secret Customer")
    supplier = contact(org2, "Org Two Secret Supplier", roles=["supplier"])
    ids["contact"] = str(customer.public_id)
    ids["invoice"] = str(_revised_invoice(org2, owner2, customer).public_id)
    ids["quote"] = str(SWEEP_FACTORIES["sales.Quote"](org2).public_id)
    ids["bill"] = str(_bill(org2, supplier).public_id)
    bank, txn = _bank(org2, owner2)
    ids["bank_account"], ids["bank_transaction"] = str(bank.public_id), str(txn.public_id)
    captured = _captured(org2)
    ids["capture_item"] = str(captured.public_id)
    ids["document"] = str(captured.document.public_id)
    obl = obligation(org2)
    ids["tax_obligation"], ids["tax_payment"] = str(obl.public_id), str(payment(obl).public_id)
    ids["loan"] = str(car_loan(org2).public_id)
    with org_context(org2):
        ids["item"] = str(make_row(Item, org2).public_id)
    ids["notification"] = str(_notification(org2, owner2).public_id)
    ids["upload_session"] = _upload_session(w["app_owner2"])
    registered = w["app_owner2"].send("POST", "/api/v1/mobile/devices", IPHONE)
    assert registered.status_code in (200, 201), registered.content[:300]
    ids["device"] = str(registered.json()["id"])
    w["ids"] = ids
    # Strings that must never appear in an answer to Org 1: Org 2's ids and names.
    w["secrets"] = {
        *ids.values(),
        str(org2.public_id),
        org2.name,
        "Org Two Secret Customer",
        "Org Two Secret Supplier",
        "ORG2-SECRET-77",
        "Taxi Org 2 secret",
    }
    return w


def stub_id(t: dict[str, Any]) -> str:
    with org_context(t["org"]):
        return str(t["run"].lines.get(worker=t["maya"]).public_id)


# ---- the report -------------------------------------------------------------------------------


@dataclass
class Row:
    who: str  # attacker | adviser-removed | org2-owner (control) …
    check: str  # org2-path | org1-path+org2-ids | org2-header | …
    method: str
    path: str  # the manifest path
    url: str  # the URL sent (ids filled)
    status: int
    expected: str  # "404" | "not 404" | "no Org 2 data" | "402 payroll"
    ok: bool
    note: str = ""


@dataclass
class Report:
    name: str
    rows: list[Row] = field(default_factory=list)

    def add(self, row: Row) -> None:
        self.rows.append(row)

    @property
    def failures(self) -> list[Row]:
        return [r for r in self.rows if not r.ok]

    def write(self, title: str, preamble: str = "") -> tuple[Path, Path]:
        REPORT_DIR.mkdir(parents=True, exist_ok=True)
        json_path = REPORT_DIR / f"{self.name}.json"
        md_path = REPORT_DIR / f"{self.name}.md"
        isolation = [r for r in self.rows if r.expected == "404"]
        refused = sum(1 for r in isolation if r.ok)
        summary = {
            "requests": len(self.rows),
            "isolation_requests": len(isolation),
            "isolation_404": refused,
            "isolation_404_percent": round(100 * refused / len(isolation), 2) if isolation else 0,
            "failures": len(self.failures),
        }
        json_path.write_text(
            json.dumps(
                {
                    "title": title,
                    "manifest": str(MANIFEST.relative_to(REPO)),
                    "summary": summary,
                    "rows": [r.__dict__ for r in self.rows],
                },
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        lines = [
            f"# {title}",
            "",
            preamble,
            "",
            f"- Manifest: `{MANIFEST.relative_to(REPO)}`",
            f"- Requests: {summary['requests']} — isolation checks: "
            f"{summary['isolation_requests']}, answered 404/405: {summary['isolation_404']} "
            f"(**{summary['isolation_404_percent']} %**)",
            f"- Failures: **{summary['failures']}**",
            "",
            "| | Who | Check | Method | Path | Status | Expected |",
            "|---|---|---|---|---|---|---|",
        ]
        for r in self.rows:
            mark = "PASS" if r.ok else "FAIL"
            note = f" — {r.note}" if r.note else ""
            lines.append(
                f"| {mark} | {r.who} | {r.check} | {r.method} | `{r.path}` | {r.status} | "
                f"{r.expected}{note} |"
            )
        md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return md_path, json_path


def code_of(answer: Any) -> str:
    """The error code of a JSON answer (``not_found``, ``self_service.…``), else ''."""
    try:
        body = json.loads(answer.content or b"null")
    except ValueError:
        return ""
    return str(body.get("code", "")) if isinstance(body, dict) else ""


def leaked(answer: Any, secrets: set[str]) -> list[str]:
    text = answer.content.decode(errors="replace")
    return sorted(s for s in secrets if s and s in text)


def control_order(entries: list[Entry]) -> Iterator[Entry]:
    """Reads first, then writes, deletions last (a write must not hide a later read)."""

    def rank(entry: Entry) -> int:
        return {"GET": 0, "DELETE": 2}.get(entry.method, 1)

    yield from sorted(entries, key=rank)


# ---- the employee-vs-employee sweep (Y-03-T26) -------------------------------------------------

#: The kinds of record that belong to ONE employee (self-service): another employee of the same
#: organisation must get exactly what a missing record gets.
#: (Upload sessions — /documents/upload-sessions — need ``documents.file.upload``, which the
#: employee role doesn't have: an employee's files go through ``/o/{org}/me/uploads``.)
EMPLOYEE_KINDS = frozenset(
    {"pay_stub", "slip", "leave_request", "my_claim", "time_entry", "my_upload"}
)
#: Keys of an error body that differ per request (support reference), not per record.
VOLATILE_KEYS = frozenset({"request_id", "reference", "trace_id"})


def employee_entries() -> list[Entry]:
    """Every manifest entry whose ids are all employee-owned kinds (stubs, slips, leave, claims,
    time, uploads) — the self-service surface, on every verb the app uses."""
    return [e for e in manifest() if e.kinds and e.kinds <= EMPLOYEE_KINDS]


def employee_sweep_world(w: dict[str, Any]) -> dict[str, Any]:
    """Employee A (Omar, an ``employee`` member of Org 2 linked to his own worker) signed in on
    the app; employee B is Org 2's employee of ``sweep_world`` (Maya) with her records in
    ``w["ids"]``. Both workers get a (test) SIN on file."""
    from numo9.people.models import Worker
    from tests.people_helpers import SIN_B, SIN_C

    t = w["t"]
    employee_a = can_sign_in(t["u_omar"])
    ids = dict(w["ids"])
    sins: list[str] = []
    with org_context(w["org2"]):
        for row, fallback in ((t["maya"], SIN_B), (t["omar"], SIN_C)):
            worker = Worker.objects.get(pk=row.pk)
            if not worker.sin:
                worker.sin = fallback
                worker.sin_last3 = fallback[-3:]
                worker.save()
            sins.append(worker.sin)
    return {
        "employee_a": employee_a,
        "app_a": MobileApp(employee_a, active_org=w["org2"]),
        "app_b": w["app_employee2"],
        "ids_b": {k: v for k, v in ids.items() if k in EMPLOYEE_KINDS},
        "sins": sins,
    }


def normalised_body(answer: Any, ids: list[str]) -> Any:
    """The answer's body with the requested ids replaced by ``<id>`` and per-request keys
    dropped — two refusals are "the same body" when these are equal."""
    text = answer.content.decode(errors="replace")
    for value in ids:
        text = text.replace(value, "<id>")
    try:
        body = json.loads(text or "null")
    except ValueError:
        return text
    if isinstance(body, dict):
        return {k: v for k, v in body.items() if k not in VOLATILE_KEYS}
    return body


def sin_patterns(sin: str) -> list[str]:
    """A SIN as it could be written: 046454286, 046 454 286, 046-454-286."""
    groups = (sin[:3], sin[3:6], sin[6:])
    return [sin, " ".join(groups), "-".join(groups)]
