import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { IntlWrapper, renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import frCA from "../../messages/fr-CA.json";
import type { DocRequestDetail } from "./api";
import { detail, item, json, ORG, REQUEST, upload } from "./fixtures";
import { PortalChecklist, PortalRequestsList } from "./PortalChecklist";

/**
 * O-03-T11 — the client's checklist (wireframes o03-622 / o03-623). Acceptance: usable at 360 px
 * (one column, every action a ≥ 44 px button, camera capture) with no axe violations. Also: drag
 * and drop and the file picker upload with progress, type / size checked first, a duplicate is
 * warned about, "Replace the file" sends a new version, "Not applicable…" needs a reason; French.
 * Playwright (mobile viewport) not executed — see the commit.
 */

const BASE = `/api/v1/o/${ORG}/document-requests/${REQUEST}`;

class FakeXhr {
  static last: FakeXhr | null = null;
  static answer: { status: number; body: unknown } = { status: 201, body: {} };
  upload: { onprogress: ((event: ProgressEvent) => void) | null } = { onprogress: null };
  onload: (() => void) | null = null;
  onerror: (() => void) | null = null;
  status = 0;
  responseText = "";
  withCredentials = false;
  url = "";
  headers: Record<string, string> = {};
  sent: FormData | null = null;
  open(_method: string, url: string) {
    this.url = url;
  }
  setRequestHeader(name: string, value: string) {
    this.headers[name] = value;
  }
  send(body: FormData) {
    FakeXhr.last = this;
    this.sent = body;
    this.upload.onprogress?.({ lengthComputable: true, loaded: 50, total: 100 } as ProgressEvent);
    setTimeout(() => {
      this.status = FakeXhr.answer.status;
      this.responseText = JSON.stringify(FakeXhr.answer.body);
      this.onload?.();
    }, 0);
  }
}

function mockApi(first: DocRequestDetail, answers: Record<string, () => Response> = {}) {
  return vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = String(input);
    if (url.includes("/auth/csrf")) return json({ csrfToken: "tok" });
    const method = (init?.method ?? "GET").toUpperCase();
    const answer = answers[`${method} ${url}`];
    if (answer) return answer();
    if (method === "GET" && url === BASE) return json(first);
    return json({ detail: "unexpected" }, 500);
  });
}

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

const pdf = (name = "t4.pdf") => new File(["%PDF-1.4"], name, { type: "application/pdf" });

it("is usable on a phone: large buttons, camera capture, no axe violations", async () => {
  mockApi(detail());
  const { container } = renderWithIntl(<PortalChecklist org={ORG} requestId={REQUEST} />);
  await screen.findByRole("heading", { level: 1, name: "Year-end 2026 documents" });
  expect(screen.getByText("Lakeview CPA · due 2027-02-15")).toBeVisible();
  expect(screen.getByRole("progressbar", { name: "Completion" })).toHaveAttribute(
    "aria-valuenow",
    "0",
  );
  const card = container.querySelector('[data-checklist-item="i1"]') as HTMLElement;
  for (const name of ["Choose a file", "Take a photo"]) {
    expect(within(card).getByRole("button", { name })).toHaveClass("min-h-touch-target");
  }
  expect(within(card).getByRole("button", { name: "“T4 slips” doesn't apply" })).toHaveClass(
    "min-h-touch-target",
  );
  expect(within(card).getByLabelText("Take a photo for “T4 slips”")).toHaveAttribute(
    "capture",
    "environment",
  );
  expect(within(card).getByLabelText("Choose a file for “T4 slips”")).toHaveAttribute(
    "accept",
    expect.stringContaining(".pdf"),
  );
  // One column of cards: no multi-column grid on the list.
  expect(container.querySelector("[data-checklist] ul")).toHaveClass("flex-col");
  await expectNoAxeViolations(container);
});

it("uploads by drag and drop with progress; a duplicate is warned about", async () => {
  vi.stubGlobal("XMLHttpRequest", FakeXhr);
  const after = detail({
    items: detail().items.map((row) =>
      row.id === "i1"
        ? { ...row, status: "uploaded", uploads: [upload({ duplicate: true })] }
        : row,
    ),
    warning: "You already sent this file (t4-2026.pdf): Numo9 kept one copy and linked it.",
  });
  FakeXhr.answer = { status: 201, body: after };
  mockApi(detail());
  const { container } = renderWithIntl(<PortalChecklist org={ORG} requestId={REQUEST} />);
  await screen.findByRole("heading", { level: 1 });
  const zone = container.querySelector(
    '[data-checklist-item="i1"] [data-drop-zone]',
  ) as HTMLElement;
  fireEvent.dragOver(zone);
  expect(zone).toHaveAttribute("data-over");
  fireEvent.drop(zone, { dataTransfer: { files: [pdf()] } });
  expect(await screen.findByRole("progressbar", { name: "Upload of t4.pdf" })).toHaveAttribute(
    "aria-valuenow",
    "50",
  );
  await waitFor(() =>
    expect(screen.getByRole("status")).toHaveTextContent("You already sent this file"),
  );
  expect(FakeXhr.last?.url).toBe(`${BASE}/items/i1/upload`);
  expect(FakeXhr.last?.headers["X-CSRFToken"]).toBe("tok");
  expect((FakeXhr.last?.sent?.get("file") as File).name).toBe("t4.pdf");
  const card = container.querySelector('[data-checklist-item="i1"]') as HTMLElement;
  expect(within(card).getByText("Uploaded")).toBeVisible();
  expect(within(card).getByRole("button", { name: "Replace the file" })).toBeVisible();
});

it("checks type and size first; replaces a file; a refused upload explains why", async () => {
  vi.stubGlobal("XMLHttpRequest", FakeXhr);
  FakeXhr.last = null;
  mockApi(detail());
  const user = userEvent.setup({ applyAccept: false });
  const { container } = renderWithIntl(<PortalChecklist org={ORG} requestId={REQUEST} />);
  await screen.findByRole("heading", { level: 1 });
  await user.upload(
    screen.getByLabelText("Choose a file for “T4 slips”"),
    new File(["MZ"], "setup.exe", { type: "application/octet-stream" }),
  );
  const card = container.querySelector('[data-checklist-item="i1"]') as HTMLElement;
  expect(within(card).getByRole("alert")).toHaveTextContent("setup.exe can't be sent");
  expect(FakeXhr.last).toBeNull(); // never sent
  const big = new File(["x"], "scan.pdf", { type: "application/pdf" });
  Object.defineProperty(big, "size", { value: 26 * 1024 * 1024 });
  await user.upload(screen.getByLabelText("Choose a file for “T4 slips”"), big);
  expect(within(card).getByRole("alert")).toHaveTextContent("scan.pdf is larger than 25 MB");

  // The uploaded bank statements: Replace sends a new version; the server's refusal is shown.
  FakeXhr.answer = {
    status: 415,
    body: { detail: "fake.pdf isn't what its name says.", code: "files.type_mismatch" },
  };
  const bank = container.querySelector('[data-checklist-item="i2"]') as HTMLElement;
  expect(within(bank).getByText("Sent: td-dec.pdf")).toBeVisible();
  expect(within(bank).getByText("Your earlier file is kept in the history.")).toBeVisible();
  await user.upload(
    within(bank).getByLabelText("Replace the file for “December bank statements”"),
    pdf("fake.pdf"),
  );
  expect(await within(bank).findByRole("alert")).toHaveTextContent("isn't what its name says");
});

it("not applicable asks why; rejected items show the comment; French", async () => {
  const rejected = detail({
    items: [
      item({ status: "rejected", review_comment: "Page 2 is missing", uploads: [upload()] }),
      item({ id: "i3", label: "Asset invoices", required: false, due_date: null }),
    ],
  });
  const answered = detail({
    items: [
      rejected.items[0]!,
      { ...rejected.items[1]!, status: "na", na_reason: "Nothing bought" },
    ],
  });
  mockApi(rejected, {
    [`POST ${BASE}/items/i3/not-applicable`]: () => json(answered),
  });
  const user = userEvent.setup();
  const { container, unmount } = renderWithIntl(<PortalChecklist org={ORG} requestId={REQUEST} />);
  await screen.findByRole("heading", { level: 1 });
  const first = container.querySelector('[data-checklist-item="i1"]') as HTMLElement;
  expect(within(first).getByText("Your accountant: “Page 2 is missing”")).toBeVisible();
  expect(within(first).getByRole("button", { name: "Replace the file" })).toBeVisible();
  await user.click(screen.getByRole("button", { name: "“Asset invoices” doesn't apply" }));
  const dialog = await screen.findByRole("dialog");
  expect(within(dialog).getByRole("button", { name: "Send" })).toBeDisabled();
  await user.type(
    within(dialog).getByLabelText("Tell your accountant why (required)"),
    "Nothing bought",
  );
  await user.click(within(dialog).getByRole("button", { name: "Send" }));
  expect(await screen.findByText("Not applicable: “Nothing bought”")).toBeVisible();
  unmount();

  const { container: fr } = renderWithIntlFr();
  await within(fr).findByRole("heading", { level: 1 });
  expect(within(fr).getAllByRole("button", { name: "Prendre une photo" }).length).toBeGreaterThan(
    0,
  );
});

function renderWithIntlFr() {
  return renderWithIntl(
    <IntlWrapper locale="fr-CA" messages={frCA}>
      <PortalChecklist org={ORG} requestId={REQUEST} />
    </IntlWrapper>,
  );
}

it("lists the organisation's requests", async () => {
  vi.spyOn(globalThis, "fetch").mockResolvedValue(json({ requests: [detail()] }));
  renderWithIntl(<PortalRequestsList org={ORG} />);
  expect(await screen.findByRole("link", { name: "Year-end 2026 documents" })).toHaveAttribute(
    "href",
    `/o/${ORG}/document-requests/${REQUEST}`,
  );
  expect(screen.getByText("Lakeview CPA · 0 of 3 done")).toBeVisible();
});
