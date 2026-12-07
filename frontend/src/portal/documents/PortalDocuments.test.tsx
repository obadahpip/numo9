import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { vi } from "vitest";

import { detail, REQUEST, upload } from "@/practice-requests/fixtures";
import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";
import { json, mockFetch, ORG, ORGS, session } from "../fixtures";
import { PortalShell } from "../PortalShell";
import { PortalDocuments, PortalRequest } from "./PortalDocuments";

/**
 * O-05-T13 — the Documents section with the O-03-T11 checklist embedded. Acceptance: "Upload path
 * works from portal" — the embedded checklist uploads to the organisation's request item
 * (`o/<org>/document-requests/<id>/items/<item>/upload`) and links stay inside the portal.
 * Playwright not executed — see the commit.
 */

vi.mock("next/navigation", () => ({
  usePathname: () => `/portal/${ORG}/documents`,
  useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
}));

const BASE = `/api/v1/o/${ORG}/portal/`;
const REQUESTS = `/api/v1/o/${ORG}/document-requests`;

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
    setTimeout(() => {
      this.status = FakeXhr.answer.status;
      this.responseText = JSON.stringify(FakeXhr.answer.body);
      this.onload?.();
    }, 0);
  }
}

function shell(children: React.ReactNode, answers: Record<string, () => Response>) {
  mockFetch({
    [`GET ${BASE}session`]: () => json(session()),
    ["GET /api/v1/me/portal-organisations"]: () => json(ORGS),
    ...answers,
  });
  return renderWithIntl(<PortalShell org={ORG}>{children}</PortalShell>);
}

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

it("lists letters and the accountant's requests with portal links", async () => {
  const { container } = shell(<PortalDocuments />, {
    [`GET ${BASE}signatures`]: () =>
      json({
        pending: [
          {
            id: "l1",
            version: 1,
            status: "sent",
            engagement: { title: "Year-end 2026", practice: "Lakeview CPA" },
          },
        ],
        signed: [],
        may_sign: true,
      }),
    [`GET ${REQUESTS}`]: () => json({ requests: [detail()] }),
  });
  await screen.findByRole("heading", { level: 1, name: "Documents" });
  expect(await screen.findByRole("link", { name: "Read and sign" })).toHaveAttribute(
    "href",
    `/portal/${ORG}/documents/sign/l1`,
  );
  const request = await screen.findByRole("link", { name: "Year-end 2026 documents" });
  expect(request).toHaveAttribute("href", `/portal/${ORG}/documents/requests/${REQUEST}`);
  expect(
    screen.getByRole("heading", { level: 2, name: "Requests from your accountant" }),
  ).toBeVisible();
  await expectNoAxeViolations(container);
});

it("uploads from the portal through the embedded checklist", async () => {
  vi.stubGlobal("XMLHttpRequest", FakeXhr);
  const after = detail({
    items: detail().items.map((row) =>
      row.id === "i1" ? { ...row, status: "uploaded", uploads: [upload()] } : row,
    ),
  });
  FakeXhr.answer = { status: 201, body: after };
  const { container } = shell(<PortalRequest id={REQUEST} />, {
    [`GET ${REQUESTS}/${REQUEST}`]: () => json(detail()),
  });
  await screen.findByRole("heading", { level: 1 });
  const zone = container.querySelector(
    '[data-checklist-item="i1"] [data-drop-zone]',
  ) as HTMLElement;
  fireEvent.drop(zone, {
    dataTransfer: { files: [new File(["%PDF-1.4"], "t4.pdf", { type: "application/pdf" })] },
  });
  await waitFor(() => expect(FakeXhr.last?.url).toBe(`${REQUESTS}/${REQUEST}/items/i1/upload`));
  const card = container.querySelector('[data-checklist-item="i1"]') as HTMLElement;
  await within(card).findByText("Uploaded");
  const back = container.querySelector(`a[href="/portal/${ORG}/documents"]`);
  expect(back).not.toBeNull(); // the checklist's way back stays in the portal
});
