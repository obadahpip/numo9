// Y-02-T45 — read-only / grace / demo states across the owner screens (U-03 / U-04).
// Acceptance: "Read-only org cannot submit any write; banner explains" — the banner under the
// header names the reason and the date (no link to buy or manage anything), and every write
// button built on useWriteGuard() (spend money, send invoice, approve bill — the Y-02 screens use
// the same hook; the reorder screen's "Create draft orders" in this tree) is disabled with the
// reason and a press sends nothing. Grace: days left; demo: banner + watermark; a read-only 402
// in the middle of a session disables the writes at once.
import { QueryClient, useMutation } from "@tanstack/react-query";
import { fireEvent, screen, waitFor, within } from "@testing-library/react-native";

import { unwrap, type ApiClient } from "@/api";
import {
  clearGated,
  EntitlementsProvider,
  orgStateOf,
  useReportGated,
  useWriteGuard,
  type Entitlements,
} from "@/entitlements";
import { useOrgStore } from "@/state";
import { createTestApiClient } from "@/test/api";
import {
  BIRCH,
  entitlementsBody,
  entitlementsEndpoint,
  openMore,
  resetMoreState,
} from "@/test/more";
import { apiUrl, http, HttpResponse, server } from "@/test/msw";
import { goOnline, setNetworkOnline } from "@/test/net";
import { renderWithProviders } from "@/test/render";
import { Button } from "@/ui";

jest.setTimeout(30_000);

const ORG = BIRCH.id;
const NOW = Date.parse("2026-12-16T12:00:00Z");

function body(overrides: Record<string, unknown>) {
  return entitlementsBody(
    ["accounting.bank_transactions.write", "accounting.invoices.write", "accounting.bills.approve"],
    overrides,
  );
}

const READ_ONLY = body({
  mode: "read_only",
  reason: "payment_failed",
  since: "2026-12-01T05:00:00Z",
  status: "read_only",
  features: ["accounting.invoices.read"],
});

beforeEach(() => {
  setNetworkOnline(true);
  resetMoreState();
  clearGated();
});

describe("orgStateOf", () => {
  const data = (overrides: Record<string, unknown>) => body(overrides) as unknown as Entitlements;

  test("normal: full mode, active / trialing / no bootstrap", () => {
    expect(orgStateOf(undefined).kind).toBe("normal");
    expect(orgStateOf(data({})).kind).toBe("normal");
    expect(orgStateOf(data({ reason: "trialing" })).kind).toBe("normal");
  });

  test("read-only: the reason (unknown reasons → other) and since", () => {
    const state = orgStateOf(READ_ONLY as unknown as Entitlements);
    expect(state).toMatchObject({
      kind: "read_only",
      readOnlyReason: "payment_failed",
      since: "2026-12-01T05:00:00Z",
    });
    expect(orgStateOf(data({ mode: "read_only", reason: "read_only" })).readOnlyReason).toBe(
      "other",
    );
  });

  test("grace: past due with grace_until → whole days left (never negative)", () => {
    const grace = data({ reason: "past_due", grace_until: "2026-12-21T05:00:00Z" });
    expect(orgStateOf(grace, { now: NOW })).toMatchObject({ kind: "grace", graceDaysLeft: 5 });
    expect(orgStateOf(grace, { now: Date.parse("2027-01-01") }).graceDaysLeft).toBe(0);
  });

  test("demo, and a read-only 402 newer than the bootstrap wins", () => {
    expect(orgStateOf(data({ reason: "demo" })).kind).toBe("demo");
    const refused = { feature: null, productName: null, packages: [], at: 2000 };
    expect(orgStateOf(data({}), { dataUpdatedAt: 1000, readOnly: refused }).kind).toBe("read_only");
    expect(orgStateOf(data({}), { dataUpdatedAt: 3000, readOnly: refused }).kind).toBe("normal");
  });
});

describe("banner on the owner screens", () => {
  test("read-only: the reason and the date, what still works, ask the owner — no link", async () => {
    await openMore("/more", [entitlementsEndpoint(READ_ONLY)]);
    const banner = await screen.findByTestId("org-state-banner-read_only");
    expect(within(banner).getByText("Read-only since 1 Dec 2026")).toBeTruthy();
    expect(
      within(banner).getByText(
        "The payment failed and the grace period ended. You can still view everything. Ask your organisation's owner about the subscription.",
      ),
    ).toBeTruthy();
    expect(banner.props.accessibilityRole).toBe("alert");
    expect(within(banner).queryByRole("button")).toBeNull();
    expect(within(banner).queryByRole("link")).toBeNull();
    expect(screen.queryByTestId("demo-watermark")).toBeNull();
  });

  test("grace: days left before read-only (fr-CA)", async () => {
    const until = new Date(Date.now() + 3 * 24 * 60 * 60 * 1000 - 60_000).toISOString();
    await openMore(
      "/more",
      [entitlementsEndpoint(body({ reason: "past_due", status: "past_due", grace_until: until }))],
      "fr-CA",
    );
    const banner = await screen.findByTestId("org-state-banner-grace");
    expect(within(banner).getByText("3 jours avant la lecture seule")).toBeTruthy();
    expect(within(banner).getByText(/^Le dernier paiement a échoué\./)).toBeTruthy();
  });

  test("demo: banner + watermark over the content; normal: nothing", async () => {
    await openMore("/more", [entitlementsEndpoint(body({ reason: "demo", status: "demo" }))]);
    expect(await screen.findByTestId("org-state-banner-demo")).toBeTruthy();
    expect(screen.getByText("Demo organisation")).toBeTruthy();
    const watermark = screen.getByTestId("demo-watermark", { includeHiddenElements: true });
    expect(watermark.props.pointerEvents).toBe("none");
  });

  test("normal organisation: no banner", async () => {
    await openMore("/more", [entitlementsEndpoint(body({}))]);
    await screen.findByTestId("more-tab");
    await waitFor(() => expect(screen.queryByTestId(/org-state-banner/)).toBeNull());
  });
});

// ---- the write buttons ---------------------------------------------------------------------------

function queryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: { queries: { retry: false, gcTime: Infinity }, mutations: { retry: false } },
  });
}

/** Three owner writes as the Y-02 screens build them: useWriteGuard + a mutation. */
function OwnerWrites({ api }: { api: ApiClient }) {
  const spend = useWriteGuard("accounting.bank_transactions.write");
  const invoice = useWriteGuard("accounting.invoices.write");
  const approve = useWriteGuard("accounting.bills.approve");
  const reportGated = useReportGated();
  const send = useMutation({
    mutationFn: (path: "spend" | "invoice" | "approve") =>
      unwrap(
        api.POST("/api/v1/o/{org}/notifications/read-all", {
          params: { path: { org: ORG } },
          body: {},
          headers: { "X-Test-Write": path },
        }),
      ),
    onError: (error) => reportGated(error),
  });
  return (
    <>
      <Button
        testID="spend-money"
        label="Spend money"
        disabledReason={spend.disabledReason}
        onPress={spend.guard(() => send.mutate("spend"))}
      />
      <Button
        testID="send-invoice"
        label="Send invoice"
        disabledReason={invoice.disabledReason}
        onPress={invoice.guard(() => send.mutate("invoice"))}
      />
      <Button
        testID="approve-bill"
        label="Approve bill"
        disabledReason={approve.disabledReason}
        onPress={approve.guard(() => send.mutate("approve"))}
      />
    </>
  );
}

async function renderWrites(entitlements: ReturnType<typeof body>, writes: string[]) {
  useOrgStore.getState().setActiveOrg(ORG, "owner");
  server.use(
    entitlementsEndpoint(entitlements),
    http.post(apiUrl("/api/v1/o/:org/notifications/read-all"), ({ request }) => {
      writes.push(request.headers.get("X-Test-Write") ?? "?");
      return HttpResponse.json({ marked: 0, unread_count: 0 });
    }),
  );
  const api = createTestApiClient({ activeOrg: () => ORG });
  await renderWithProviders(
    <EntitlementsProvider api={api}>
      <OwnerWrites api={api} />
    </EntitlementsProvider>,
    { queryClient: queryClient() },
  );
}

const BUTTONS = ["spend-money", "send-invoice", "approve-bill"] as const;

test("read-only organisation: every write is disabled with the reason and sends nothing", async () => {
  const writes: string[] = [];
  await renderWrites(READ_ONLY, writes);
  for (const id of BUTTONS) {
    await waitFor(() =>
      expect(screen.getByTestId(id).props.accessibilityState).toMatchObject({ disabled: true }),
    );
  }
  for (const id of BUTTONS) {
    // The Button shows the disabled reason under it and reads it as the hint.
    expect(screen.getByTestId(id).props.accessibilityHint).toBe(
      "This organisation is read-only. You can still view everything.",
    );
  }
  for (const id of BUTTONS) await fireEvent.press(screen.getByTestId(id));
  expect(writes).toEqual([]);
});

test("full organisation: the writes go; a read-only 402 mid-session disables all of them", async () => {
  const writes: string[] = [];
  await renderWrites(body({}), writes);
  await waitFor(() =>
    expect(screen.getByTestId("spend-money").props.accessibilityState?.disabled).toBeFalsy(),
  );
  // The organisation turns read-only on the server: the next write answers 402 (and the
  // bootstrap the app refetches after it says so too).
  server.use(
    entitlementsEndpoint(READ_ONLY),
    http.post(apiUrl("/api/v1/o/:org/notifications/read-all"), ({ request }) => {
      writes.push(request.headers.get("X-Test-Write") ?? "?");
      return HttpResponse.json(
        { code: "entitlement.organisation_read_only", detail: "Read-only.", reason: "cancelled" },
        { status: 402 },
      );
    }),
  );
  await fireEvent.press(screen.getByTestId("spend-money"));
  await waitFor(() => expect(writes).toEqual(["spend"]));
  for (const id of BUTTONS) {
    await waitFor(() =>
      expect(screen.getByTestId(id).props.accessibilityState).toMatchObject({ disabled: true }),
    );
  }
  await fireEvent.press(screen.getByTestId("send-invoice"));
  await fireEvent.press(screen.getByTestId("approve-bill"));
  expect(writes).toEqual(["spend"]);
});

test("offline comes first: Needs connection", async () => {
  const writes: string[] = [];
  await renderWrites(body({}), writes);
  await goOnline(false);
  for (const id of BUTTONS) {
    await waitFor(() =>
      expect(screen.getByTestId(id).props.accessibilityHint).toBe("Needs connection"),
    );
  }
  await fireEvent.press(screen.getByTestId("approve-bill"));
  expect(writes).toEqual([]);
  await goOnline(true);
});

test("a product outside the package: that write only, with the reason", async () => {
  const writes: string[] = [];
  await renderWrites(
    body({ features: ["accounting.bank_transactions.write", "accounting.invoices.write"] }),
    writes,
  );
  await waitFor(() =>
    expect(screen.getByTestId("approve-bill").props.accessibilityState).toMatchObject({
      disabled: true,
    }),
  );
  expect(screen.getByTestId("approve-bill").props.accessibilityHint).toBe(
    "Not included in your package (Accounting)",
  );
  await fireEvent.press(screen.getByTestId("send-invoice"));
  await waitFor(() => expect(writes).toEqual(["invoice"]));
});

test("the reorder screen in this tree: no draft orders from a read-only organisation", async () => {
  let posted = 0;
  await openMore("/inventory/reorder", [
    entitlementsEndpoint(
      entitlementsBody(
        ["inventory.items.read", "accounting.purchase_orders.read", "inventory.reorder.read"],
        {
          mode: "read_only",
          reason: "trial_ended",
          since: "2026-12-01T05:00:00Z",
          products: ["accounting", "inventory"],
        },
      ),
    ),
    http.get(apiUrl("/api/v1/o/:org/inventory/reorder/suggestions"), () =>
      HttpResponse.json({ groups: [] }),
    ),
    http.post(apiUrl("/api/v1/o/:org/inventory/reorder/purchase-orders"), () => {
      posted += 1;
      return HttpResponse.json({});
    }),
  ]);
  expect(await screen.findByTestId("org-state-banner-read_only")).toBeTruthy();
  expect(
    screen.getByText(
      "The free trial ended. You can still view everything. Ask your organisation's owner about the subscription.",
    ),
  ).toBeTruthy();
  expect(screen.queryByTestId("reorder-create")).toBeNull();
  expect(posted).toBe(0);
});
