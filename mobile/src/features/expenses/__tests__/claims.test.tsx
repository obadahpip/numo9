// Y-03-T14…T18 — expense claims through the real routes (RNTL + MSW): the Requests tab's claims
// with status and reimbursement date; a new claim with a receipt photo (G-02 default tax code)
// saved as a draft — and kept in the send queue when the connection drops, sent ONCE when it's
// back (same Idempotency-Key); the mileage preview (120 km × the configured CRA rate); a claim
// with several lines submitted online after a ConfirmSheet (→ Submitted); a rejected claim with
// its reason, edited and sent again (POST …/resubmit).
import { act, configure, fireEvent, screen, waitFor, within } from "@testing-library/react-native";
import { onlineManager } from "@tanstack/react-query";

import { setAttachmentDevice, type AttachmentDevice } from "@/features/requests";
import { getSendQueue } from "@/queue";
import { useShellPrefs } from "@/shell";
import { useOrgStore } from "@/state";
import {
  CLAIM_APPROVED,
  CLAIM_DRAFT,
  CLAIM_PAID,
  CLAIM_REJECTED,
  HST_ON,
  OFFICE,
  claimDetail,
  claimsBody,
  employeeEndpoints,
  mileageRate,
  renderEmployeeApp,
} from "@/test/employee";
import { resetMockMMKV } from "@/test/mmkv";
import { apiUrl, http, HttpResponse, server } from "@/test/msw";
import { goOnline, setNetworkOnline } from "@/test/net";

import { mileagePreview, setReceiptCapture, type ReceiptCapture } from "..";

configure({ asyncUtilTimeout: 10_000 });
jest.setTimeout(60_000);

const NEW_ID = "c1a10000-0000-4000-8000-0000000000ff";
const DOC_ID = "d0c00000-0000-4000-8000-000000000123";

let created: { body: Record<string, unknown>; key: string | null }[];
let patched: { id: string; body: Record<string, unknown> }[];
let actions: string[];
let uploads: number;
let previousCapture: ReceiptCapture;
let previousDevice: AttachmentDevice;

const capture: ReceiptCapture = {
  take: jest.fn(async () => ({
    id: null,
    name: "receipt-1.jpg",
    uri: "file:///documents/numo9-receipts/receipt-1.jpg",
    size: 480_000,
    mimeType: "image/jpeg",
  })),
};
const device: AttachmentDevice = {
  pick: async () => null,
  send: jest.fn(async () => undefined),
};

beforeEach(async () => {
  resetMockMMKV();
  useOrgStore.getState().clear();
  useShellPrefs.getState().clear();
  await getSendQueue().clear();
  created = [];
  patched = [];
  actions = [];
  uploads = 0;
  previousCapture = setReceiptCapture(capture);
  previousDevice = setAttachmentDevice(device);
  server.use(
    ...employeeEndpoints(),
    http.post(apiUrl("/api/v1/o/:org/me/uploads"), () => {
      uploads += 1;
      return HttpResponse.json(
        {
          document: { id: DOC_ID, name: "receipt-1.jpg" },
          upload: { url: "https://storage.numo9.test/up", fields: { key: "k" } },
          max_size: 26214400,
        },
        { status: 201 },
      );
    }),
    http.post(apiUrl("/api/v1/o/:org/me/uploads/:id/finalize"), () =>
      HttpResponse.json({ id: DOC_ID, name: "receipt-1.jpg" }),
    ),
    http.post(apiUrl("/api/v1/me/employee/claims"), async ({ request }) => {
      const body = (await request.json()) as Record<string, unknown>;
      created.push({ body, key: request.headers.get("Idempotency-Key") });
      return HttpResponse.json(claimDetail(NEW_ID, "draft", { title: body.title }), {
        status: 201,
      });
    }),
    http.patch(apiUrl("/api/v1/me/employee/claims/:id"), async ({ request, params }) => {
      const body = (await request.json()) as Record<string, unknown>;
      patched.push({ id: String(params.id), body });
      return HttpResponse.json(claimDetail(String(params.id), "rejected"));
    }),
    http.post(apiUrl("/api/v1/me/employee/claims/:id/submit"), ({ params }) => {
      actions.push(`submit:${String(params.id)}`);
      return HttpResponse.json(claimDetail(String(params.id), "submitted"));
    }),
    http.post(apiUrl("/api/v1/me/employee/claims/:id/resubmit"), ({ params }) => {
      actions.push(`resubmit:${String(params.id)}`);
      return HttpResponse.json(claimDetail(String(params.id), "submitted"));
    }),
  );
});

afterEach(async () => {
  setReceiptCapture(previousCapture);
  setAttachmentDevice(previousDevice);
  await goOnline(true);
  onlineManager.setOnline(true);
});

describe("claims list (Y-03-T14)", () => {
  test("statuses and reimbursement dates, filter by status", async () => {
    await renderEmployeeApp("/requests");
    expect(await screen.findByTestId(`claim-status-${CLAIM_DRAFT}`)).toHaveTextContent("Draft");
    expect(screen.getByTestId(`claim-status-${CLAIM_REJECTED}`)).toHaveTextContent("Rejected");
    expect(screen.getByTestId(`claim-status-${CLAIM_PAID}`)).toHaveTextContent("Reimbursed");
    expect(screen.getByTestId(`claim-status-${CLAIM_APPROVED}`)).toHaveTextContent("Approved");
    expect(
      within(screen.getByTestId(`claim-row-${CLAIM_PAID}`)).getByText("Reimbursed on 11 Dec 2026"),
    ).toBeTruthy();
    expect(
      within(screen.getByTestId(`claim-row-${CLAIM_APPROVED}`)).getByText(
        "Reimbursement expected by 5 Jan 2027",
      ),
    ).toBeTruthy();
    expect(screen.getByTestId(`claim-total-${CLAIM_PAID}`)).toHaveTextContent("$86.40");
    await fireEvent.press(within(screen.getByTestId("claims-filter")).getByText("Reimbursed"));
    expect(screen.queryByTestId(`claim-row-${CLAIM_DRAFT}`)).toBeNull();
    expect(screen.getByTestId(`claim-row-${CLAIM_PAID}`)).toBeTruthy();
  });

  test("no claim yet: the empty state; a failure: the error with retry", async () => {
    server.use(
      http.get(apiUrl("/api/v1/me/employee/claims"), () =>
        HttpResponse.json({ counts: {}, results: [] }),
      ),
    );
    await renderEmployeeApp("/requests");
    expect(
      await screen.findByText("No expense claims yet. Add a receipt or a trip to start one."),
    ).toBeTruthy();
  });

  test("a failing list shows the error with Try again", async () => {
    server.use(
      http.get(apiUrl("/api/v1/me/employee/claims"), () =>
        HttpResponse.json({ detail: "Down", code: "server_error" }, { status: 503 }),
      ),
    );
    await renderEmployeeApp("/requests");
    const section = await screen.findByTestId("claims-section");
    expect(await within(section).findByText("Try again")).toBeTruthy();
  });

  test("fr-CA: statuses and dates in French", async () => {
    await renderEmployeeApp("/requests", "fr-CA");
    expect(await screen.findByTestId(`claim-status-${CLAIM_PAID}`)).toHaveTextContent("Remboursée");
    expect(screen.getByText("Demandes de remboursement")).toBeTruthy();
    expect(screen.getByText(/Remboursée le 11 déc\. 2026/)).toBeTruthy();
  });
});

describe("new claim with a receipt photo (Y-03-T15)", () => {
  test("photo, amount, category; tax defaults to the G-02 code; saved once with a key", async () => {
    const app = await renderEmployeeApp("/claims/new");
    await fireEvent.press(await screen.findByTestId("claim-line-0-receipt-camera"));
    expect(await screen.findByTestId("claim-line-0-receipt-name")).toHaveTextContent(
      "receipt-1.jpg",
    );
    await fireEvent.changeText(screen.getByTestId("claim-line-0-amount"), "56.50");
    await fireEvent.press(screen.getByTestId("claim-line-0-category"));
    const sheet = await screen.findByTestId("claim-line-0-category-sheet");
    await fireEvent.press(within(sheet).getByText("Office supplies"));
    // the tax picker shows the organisation's default purchase code
    await waitFor(() =>
      expect(screen.getByTestId("claim-line-0-tax")).toHaveTextContent(/HST 13 % \(ON\)/),
    );
    await fireEvent.changeText(screen.getByTestId("claim-title"), "Client visit");
    expect(screen.getByTestId("claim-total-preview")).toHaveTextContent("$56.50");
    await fireEvent.press(screen.getByTestId("claim-save"));
    await waitFor(() => expect(created).toHaveLength(1));
    expect(created[0]!.key).toBeTruthy();
    expect(created[0]!.body).toMatchObject({
      title: "Client visit",
      lines: [
        {
          kind: "receipt",
          amount: "56.50",
          account: OFFICE,
          tax_code: HST_ON,
          receipt: DOC_ID,
        },
      ],
    });
    expect(uploads).toBe(1);
    expect(await screen.findByText("Draft saved.")).toBeTruthy();
    await waitFor(() => expect(app.getPathname()).toBe(`/claims/${NEW_ID}`));
  });

  test("the connection drops while saving: kept with its photo, sent once when back", async () => {
    let attempts = 0;
    const keys: (string | null)[] = [];
    server.use(
      http.post(apiUrl("/api/v1/me/employee/claims"), async ({ request }) => {
        attempts += 1;
        keys.push(request.headers.get("Idempotency-Key"));
        if (attempts === 1) return HttpResponse.error();
        const body = (await request.json()) as Record<string, unknown>;
        created.push({ body, key: request.headers.get("Idempotency-Key") });
        return HttpResponse.json(claimDetail(NEW_ID, "draft"), { status: 201 });
      }),
    );
    const app = await renderEmployeeApp("/claims/new");
    await fireEvent.press(await screen.findByTestId("claim-line-0-receipt-camera"));
    await screen.findByTestId("claim-line-0-receipt-name");
    await fireEvent.changeText(screen.getByTestId("claim-line-0-amount"), "12.00");
    await fireEvent.press(screen.getByTestId("claim-save"));
    expect(
      await screen.findByText(
        "No connection: your claim is saved on this phone and sends when you’re back online.",
      ),
    ).toBeTruthy();
    await waitFor(() => expect(app.getPathname()).not.toBe("/claims/new"));
    const [job] = getSendQueue().getJobs();
    expect(job).toMatchObject({ type: "expense-draft", status: "pending" });
    expect(job!.payload).toMatchObject({
      claimId: null,
      receipts: [{ line: 0, uri: "file:///documents/numo9-receipts/receipt-1.jpg" }],
    });

    setNetworkOnline(true);
    await act(async () => {
      await getSendQueue().flush({ resetBackoff: true });
    });
    expect(attempts).toBe(2);
    expect(keys[1]).toBe(keys[0]);
    expect(created).toHaveLength(1);
    expect((created[0]!.body.lines as { receipt: string }[])[0]!.receipt).toBe(DOC_ID);
    expect(getSendQueue().getJobs()[0]).toMatchObject({ status: "done" });
    await act(async () => {
      await getSendQueue().flush({ resetBackoff: true });
    });
    expect(attempts).toBe(2); // never twice
  });

  test("the server refuses the draft: it stays in the form with the message", async () => {
    server.use(
      http.post(apiUrl("/api/v1/me/employee/claims"), () =>
        HttpResponse.json(
          { detail: "That category doesn't exist.", code: "invalid" },
          { status: 400 },
        ),
      ),
    );
    await renderEmployeeApp("/claims/new");
    await fireEvent.changeText(await screen.findByTestId("claim-line-0-amount"), "12.00");
    await fireEvent.press(screen.getByTestId("claim-save"));
    expect(await screen.findByTestId("claim-form-error")).toHaveTextContent(
      "That category doesn't exist.",
    );
    expect(getSendQueue().getJobs()).toHaveLength(0);
  });
});

describe("mileage (Y-03-T16)", () => {
  test("120 km × the configured rate = the preview total (integer cents)", () => {
    expect(mileagePreview(1200, mileageRate()).cents).toBe(8640); // 120 × 0.72 = 86.40
    expect(mileagePreview(1200, mileageRate({ first_tier_rate: "0.70" })).cents).toBe(8400);
    // tiers: 4,950 km already claimed → 50 km at 0.72 + 70 km at 0.66
    const tiered = mileagePreview(1200, mileageRate({ year_to_date_km: "4950" }));
    expect(tiered).toEqual({ cents: 3600 + 4620, firstTierKm: 50, secondTierKm: 70 });
    // an odd rate rounds half up to the cent: 33.3 km × 0.725 = 24.1425 → 24.14
    expect(mileagePreview(333, mileageRate({ first_tier_rate: "0.725" })).cents).toBe(2414);
  });

  test("the mileage claim screen: km, rate from the server, preview, purpose", async () => {
    const rates: URLSearchParams[] = [];
    server.use(
      http.get(apiUrl("/api/v1/me/employee/claims/mileage-rate"), ({ request }) => {
        rates.push(new URL(request.url).searchParams);
        return HttpResponse.json(mileageRate({ year_to_date_km: "1200" }));
      }),
    );
    await renderEmployeeApp("/claims/new?kind=mileage");
    await fireEvent.changeText(await screen.findByTestId("claim-line-0-km"), "120");
    await fireEvent.changeText(screen.getByTestId("claim-line-0-purpose"), "Site visit Kingston");
    expect(await screen.findByTestId("claim-line-0-preview")).toHaveTextContent("$86.40");
    expect(screen.getByTestId("claim-total-preview")).toHaveTextContent("$86.40");
    expect(
      screen.getByText("CRA rate: $0.72 per km for the first 5000 km of the year, then $0.66"),
    ).toBeTruthy();
    expect(screen.getByText("1,200 km already claimed this year")).toBeTruthy();
    expect(rates[0]!.get("date")).toMatch(/^\d{4}-\d{2}-\d{2}$/);
    // from / to with the distance
    await fireEvent.press(screen.getByTestId("claim-line-0-route"));
    await fireEvent.changeText(screen.getByTestId("claim-line-0-from"), "Toronto");
    await fireEvent.changeText(screen.getByTestId("claim-line-0-to"), "Kingston");
    await fireEvent.press(screen.getByTestId("claim-save"));
    await waitFor(() => expect(created).toHaveLength(1));
    expect(created[0]!.body.lines).toEqual([
      expect.objectContaining({
        kind: "mileage",
        distance_km: "120.0",
        from_place: "Toronto",
        to_place: "Kingston",
        description: "Site visit Kingston",
        amount: "0.00",
      }),
    ]);
  });
});

describe("several lines, submit online (Y-03-T17)", () => {
  test("a receipt and a trip in one claim, ConfirmSheet, then Submitted", async () => {
    server.use(
      http.get(apiUrl("/api/v1/me/employee/claims/:id"), ({ params }) =>
        params.id === "mileage-rate"
          ? HttpResponse.json(mileageRate())
          : HttpResponse.json(
              claimDetail(String(params.id), actions.length ? "submitted" : "draft", {
                number: "EXP-0009",
                total: "142.90",
              }),
            ),
      ),
    );
    const app = await renderEmployeeApp("/claims/new");
    await fireEvent.changeText(await screen.findByTestId("claim-line-0-amount"), "56.50");
    await fireEvent.press(screen.getByTestId("claim-add-trip"));
    await fireEvent.changeText(await screen.findByTestId("claim-line-1-km"), "120");
    expect(await screen.findByTestId("claim-line-1-preview")).toHaveTextContent("$86.40");
    expect(screen.getByTestId("claim-total-preview")).toHaveTextContent("$142.90");
    await fireEvent.press(screen.getByTestId("claim-submit"));
    const confirm = await screen.findByTestId("claim-confirm");
    expect(within(confirm).getByText("Submit this claim?")).toBeTruthy();
    expect(within(confirm).getByText("$142.90")).toBeTruthy();
    expect(created).toHaveLength(0); // nothing sent before confirming
    await fireEvent.press(screen.getByTestId("claim-confirm-confirm"));
    await waitFor(() => expect(actions).toEqual([`submit:${NEW_ID}`]));
    expect(created).toHaveLength(1);
    expect((created[0]!.body.lines as unknown[]).length).toBe(2);
    await waitFor(() => expect(app.getPathname()).toBe(`/claims/${NEW_ID}`));
    expect(await screen.findByTestId("claim-detail-status")).toHaveTextContent("Submitted");
  });

  test("offline: Submit says Needs connection and sends nothing", async () => {
    await renderEmployeeApp("/claims/new");
    await fireEvent.changeText(await screen.findByTestId("claim-line-0-amount"), "56.50");
    await goOnline(false);
    await waitFor(() => expect(screen.getByTestId("claim-submit")).toBeDisabled());
    expect(
      screen.getAllByText("Needs connection", { includeHiddenElements: true }).length,
    ).toBeGreaterThan(0);
    expect(actions).toEqual([]);
  });
});

describe("rejected claim (Y-03-T18)", () => {
  test("reason shown; edit and resubmit sends PATCH then resubmit", async () => {
    const app = await renderEmployeeApp(`/claims/${CLAIM_REJECTED}`);
    expect(await screen.findByTestId("claim-detail-status")).toHaveTextContent("Rejected");
    expect(screen.getByTestId("claim-detail-reason")).toHaveTextContent(
      "Reason: Missing the receipt for the lunch.",
    );
    expect(screen.getByText(/Rejected by Omar Haddad on/)).toBeTruthy();
    await fireEvent.press(screen.getByTestId("claim-edit"));
    await waitFor(() => expect(app.getPathname()).toBe("/claims/new"));
    expect(await screen.findByTestId("claim-form-rejected")).toHaveTextContent(
      "Rejected: Missing the receipt for the lunch.",
    );
    // prefilled from the claim: its receipt line, already uploaded
    expect(screen.getByTestId("claim-line-0-receipt-name")).toHaveTextContent("receipt.jpg");
    await fireEvent.changeText(screen.getByTestId("claim-line-0-amount"), "60.00");
    await fireEvent.press(screen.getByTestId("claim-submit"));
    expect(await screen.findByText("Send this claim again?")).toBeTruthy();
    await fireEvent.press(screen.getByTestId("claim-confirm-confirm"));
    await waitFor(() => expect(actions).toEqual([`resubmit:${CLAIM_REJECTED}`]));
    expect(patched).toHaveLength(1);
    expect(patched[0]!.id).toBe(CLAIM_REJECTED);
    expect((patched[0]!.body.lines as { amount: string; receipt: string }[])[0]).toMatchObject({
      amount: "60.00",
      receipt: "d0c00000-0000-4000-8000-0000000000r1",
    });
    expect(uploads).toBe(0); // the receipt on the server isn't uploaded again
    expect(created).toHaveLength(0);
  });

  test("a submitted claim is read-only", async () => {
    server.use(
      http.get(apiUrl("/api/v1/me/employee/claims/:id"), ({ params }) =>
        params.id === "mileage-rate"
          ? HttpResponse.json(mileageRate())
          : HttpResponse.json(claimDetail(String(params.id), "submitted", { can_edit: false })),
      ),
    );
    await renderEmployeeApp(`/claims/${CLAIM_DRAFT}`);
    expect(await screen.findByTestId("claim-detail-status")).toHaveTextContent("Submitted");
    expect(screen.queryByTestId("claim-edit")).toBeNull();
    expect(screen.queryByTestId("claim-detail-submit")).toBeNull();
    expect(claimsBody().results).toHaveLength(4);
  });
});
