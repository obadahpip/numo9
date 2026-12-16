// Y-01-T37: entitlement leak test from the app — an organisation without Payroll: the 402 of a
// payroll endpoint renders the GatedCard naming Payroll (never a blank or generic error), and a
// downgrade in the middle of a session removes the Payroll write buttons (and only those) from
// the first refused write.
import { QueryClient, useMutation, useQuery } from "@tanstack/react-query";
import { fireEvent, screen, waitFor } from "@testing-library/react-native";
import { useState } from "react";
import { View } from "react-native";

import { GatedError, unwrap, type ApiClient } from "@/api";
import { GatedScreen, QueryErrorView } from "@/errors";
import { useOrgStore } from "@/state";
import { createTestApiClient } from "@/test/api";
import { apiUrl, http, HttpResponse, server } from "@/test/msw";
import { renderWithProviders } from "@/test/render";
import { Button } from "@/ui";

import { clearGated, EntitlementsProvider, useEntitlement, useReportGated } from "..";

const ORG = "9a3e5d1c-2b4f-4c6d-8e7f-0a1b2c3d4e5f";

/** No retries and no garbage-collection timers (a mutation's default gcTime keeps Jest open). */
function queryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: { retry: false, gcTime: Infinity },
      mutations: { retry: false, gcTime: Infinity },
    },
  });
}

/** The backend's 402 for a payroll feature (numo9.catalogue.drf.not_in_package). */
function payroll402(feature: string) {
  return HttpResponse.json(
    {
      code: "entitlement.feature_not_in_package",
      detail: "This is part of Payroll. Your package doesn't include it.",
      feature,
      product: "payroll",
      product_name: "Payroll",
      packages: [{ code: "complete", name: "Complete" }],
    },
    { status: 402 },
  );
}

function entitlements(payroll: boolean, version: string) {
  const features = ["accounting.expense_claims.read", "accounting.expense_claims.write"];
  if (payroll)
    features.push("payroll.core.read", "payroll.hr_leave.read", "payroll.hr_leave.write");
  return {
    organisation: ORG,
    mode: "full",
    reason: "active",
    since: null,
    grace_until: null,
    trial_ends_at: null,
    trial_days_left: null,
    package: payroll ? "complete" : "accounting",
    package_name: payroll ? "Complete" : "Accounting",
    status: "active",
    founding: false,
    products: payroll ? ["accounting", "payroll"] : ["accounting"],
    read_products: [],
    features,
    version,
    product_names: { accounting: "Accounting", payroll: "Payroll" },
    packages_by_product: { payroll: [{ code: "complete", name: "Complete" }] },
    time_zone: "America/Toronto",
    viewer: { can_change_package: false },
  };
}

beforeEach(() => {
  useOrgStore.getState().setActiveOrg(ORG, "employee");
});

afterEach(() => {
  clearGated();
  useOrgStore.getState().clear();
});

function PayStubs({ api }: { api: ApiClient }) {
  const stubs = useQuery({
    queryKey: ["stubs"],
    queryFn: () =>
      unwrap(
        api.GET("/api/v1/me/employee/pay-stubs", { params: { header: { "X-Numo9-Org": ORG } } }),
      ),
  });
  if (stubs.error) return <QueryErrorView error={stubs.error} org={ORG} onOpenWeb={jest.fn()} />;
  return null;
}

test("a payroll endpoint's 402 renders the GatedCard naming Payroll", async () => {
  let sentOrg: string | null = null;
  server.use(
    http.get(apiUrl("/api/v1/me/employee/pay-stubs"), ({ request }) => {
      sentOrg = request.headers.get("X-Numo9-Org");
      return payroll402("payroll.core.read");
    }),
  );
  const api = createTestApiClient({ activeOrg: () => ORG });
  await renderWithProviders(<PayStubs api={api} />);
  expect(await screen.findByTestId("gated-card")).toBeOnTheScreen();
  expect(screen.getByText("Included in Payroll")).toBeOnTheScreen();
  expect(screen.getByText(/part of the Payroll product/)).toBeOnTheScreen();
  // No web packages link on either platform (store-checklist A8 / G7).
  expect(screen.queryByText("See packages on the web")).toBeNull();
  expect(screen.getByText("Ask your organisation's owner to add it.")).toBeOnTheScreen();
  expect(sentOrg).toBe(ORG);
});

/** The employee's request buttons, gated by product, like the Requests tab. */
function Requests({ api }: { api: ApiClient }) {
  const leave = useEntitlement("payroll.hr_leave.write");
  const claims = useEntitlement("accounting.expense_claims.write");
  const reportGated = useReportGated();
  const [refusal, setRefusal] = useState<GatedError | null>(null);
  const request = useMutation({
    mutationFn: () =>
      unwrap(
        api.POST("/api/v1/me/employee/leave/requests", {
          params: { header: { "X-Numo9-Org": ORG } },
          body: {
            policy: "vacation",
            start_date: "2026-12-28",
            end_date: "2026-12-29",
            starts_afternoon: false,
            ends_morning: false,
            note: "",
            submit: true,
          },
        }),
      ),
    onError: (error) => {
      reportGated(error);
      if (error instanceof GatedError) setRefusal(error);
    },
  });
  return (
    <View>
      {leave.state !== "gated" ? (
        <Button testID="request-leave" label="Request leave" onPress={() => request.mutate()} />
      ) : null}
      {claims.state !== "gated" ? (
        <Button testID="new-claim" label="New expense claim" onPress={jest.fn()} />
      ) : null}
      {refusal ? <GatedScreen error={refusal} compact onOpenWeb={jest.fn()} /> : null}
    </View>
  );
}

test("downgrade mid-session: the first refused write removes Payroll's write buttons", async () => {
  let downgraded = false;
  let bootstraps = 0;
  server.use(
    http.get(apiUrl(`/api/v1/o/${ORG}/entitlements`), () => {
      bootstraps += 1;
      return HttpResponse.json(entitlements(!downgraded, downgraded ? "v2" : "v1"));
    }),
    http.post(apiUrl("/api/v1/me/employee/leave/requests"), () =>
      downgraded ? payroll402("payroll.hr_leave.write") : HttpResponse.json({}, { status: 201 }),
    ),
  );
  const api = createTestApiClient({ activeOrg: () => ORG });
  await renderWithProviders(
    <EntitlementsProvider api={api}>
      <Requests api={api} />
    </EntitlementsProvider>,
    { queryClient: queryClient() },
  );
  await waitFor(() => expect(bootstraps).toBe(1));
  expect(await screen.findByTestId("request-leave")).toBeOnTheScreen();
  expect(screen.getByTestId("new-claim")).toBeOnTheScreen();

  // the owner moves to a package without Payroll on the web, while the app is open
  downgraded = true;
  fireEvent.press(screen.getByTestId("request-leave"));

  await waitFor(() => expect(screen.queryByTestId("request-leave")).toBeNull());
  expect(screen.getByText("Included in Payroll")).toBeOnTheScreen();
  expect(screen.getByTestId("new-claim")).toBeOnTheScreen(); // Accounting is still included
  await waitFor(() => expect(bootstraps).toBe(2)); // the 402 refetched the entitlements
  expect(screen.queryByTestId("request-leave")).toBeNull(); // and the new bootstrap agrees
});

test("a package without Payroll from the start never shows Payroll's write buttons", async () => {
  server.use(
    http.get(apiUrl(`/api/v1/o/${ORG}/entitlements`), () =>
      HttpResponse.json(entitlements(false, "v1")),
    ),
  );
  const api = createTestApiClient({ activeOrg: () => ORG });
  await renderWithProviders(
    <EntitlementsProvider api={api}>
      <Requests api={api} />
    </EntitlementsProvider>,
    { queryClient: queryClient() },
  );
  expect(await screen.findByTestId("new-claim")).toBeOnTheScreen();
  await waitFor(() => expect(screen.queryByTestId("request-leave")).toBeNull());
});
