// Y-01-T28: deep links and universal links — parser, app config (Associated Domains / App Links),
// and the Detox row driven through the real routes: an email link opens the right record; a
// cross-organisation link asks "Switch to <Org>?" before switching.
import { act, fireEvent, screen, waitFor, within } from "@testing-library/react-native";
import type { ExpoConfig } from "expo/config";
import { router } from "expo-router";

import {
  linkExperience,
  linkRoute,
  parseRecordLink,
  recordRoute,
  redirectLink,
  usePendingLink,
} from "@/links";
import { useShellPrefs } from "@/shell";
import { useOrgStore } from "@/state";
import { createTestSession } from "@/test/auth";
import { approvalsEndpoints } from "@/test/approvals";
import { resetMockMMKV } from "@/test/mmkv";
import { server } from "@/test/msw";
import { ORG_IDS, organisation, renderApp, shellEndpoints, signedInSession } from "@/test/shell";

import buildConfig, { LINK_HOSTS, OPEN_WITH_INTENT_FILTER } from "../../../app.config";

const BILL = "7c1d9a52-aaaa-4aaa-8aaa-000000000042";
const birch = organisation();
const alder = organisation({ id: ORG_IDS.alder, name: "Alder Bakery" });

// Y-02-T25: the bill screen these links open loads its record (MSW answers, no real network).
beforeEach(() => server.use(...approvalsEndpoints().handlers));

beforeEach(() => {
  resetMockMMKV();
  useOrgStore.getState().clear();
  useShellPrefs.getState().clear();
  usePendingLink.setState({ path: null });
});

describe("parseRecordLink", () => {
  test.each([
    [`numo9://org/${ORG_IDS.birch}/bills/${BILL}`, "bills"],
    [`https://app.numo9.ca/org/${ORG_IDS.birch}/expense-claims/${BILL}`, "expense-claims"],
    [`/org/${ORG_IDS.birch}/tax-payments/${BILL}`, "tax-payments"],
    [`/org/${ORG_IDS.birch}/capture/${BILL}`, "capture"],
    [`/org/${ORG_IDS.birch}/pay-stubs/${BILL}`, "pay-stubs"],
    [`/org/${ORG_IDS.birch}/slips/${BILL}`, "slips"],
    [`/org/${ORG_IDS.birch}/leave/${BILL}`, "leave"],
    // The web app's addresses (emails, notification links).
    [`https://app.numo9.ca/o/${ORG_IDS.birch}/purchases/bills/${BILL}`, "bills"],
    [`/o/${ORG_IDS.birch}/sales/invoices/${BILL}/email`, "invoices"],
    [`https://staging.numo9.ca/o/${ORG_IDS.birch}/tax/payments/${BILL}?x=1`, "tax-payments"],
    [`/o/${ORG_IDS.birch}/purchases/expense-claims/${BILL}`, "expense-claims"],
    [`/o/${ORG_IDS.birch}/purchases/capture/${BILL}`, "capture"],
  ])("%s → %s", (input, kind) => {
    expect(parseRecordLink(input)).toEqual({ orgId: ORG_IDS.birch, kind, id: BILL });
  });

  test.each([
    `https://evil.example/org/${ORG_IDS.birch}/bills/${BILL}`,
    `http://app.numo9.ca/org/${ORG_IDS.birch}/bills/${BILL}`,
    `/org/${ORG_IDS.birch}/payroll/${BILL}`,
    `/org/${ORG_IDS.birch}/bills/../../x`,
    `/o/${ORG_IDS.birch}/contacts`,
    "",
    "not a url",
  ])("refuses %s", (input) => {
    expect(parseRecordLink(input)).toBeNull();
  });

  test("routes and experiences", () => {
    const link = { orgId: ORG_IDS.birch, kind: "bills" as const, id: BILL };
    expect(linkRoute(link)).toBe(`/org/${ORG_IDS.birch}/bills/${BILL}`);
    expect(recordRoute("capture", BILL)).toBe(`/captures/${BILL}`);
    expect(recordRoute("pay-stubs", BILL)).toBe(`/pay-stubs/${BILL}`);
    expect(linkExperience("bills")).toBe("owner");
    expect(linkExperience("slips")).toBe("employee");
  });

  test("redirectLink (Expo Router native intent) rewrites and remembers record links", () => {
    expect(redirectLink(`https://app.numo9.ca/o/${ORG_IDS.birch}/purchases/bills/${BILL}`)).toBe(
      "/",
    );
    expect(usePendingLink.getState().path).toBe(`/org/${ORG_IDS.birch}/bills/${BILL}`);
    expect(redirectLink("numo9://queue")).toBe("/queue");
    expect(redirectLink("https://evil.example/x")).toBe("/");
  });
});

describe("app config", () => {
  function config(variant: string): ExpoConfig {
    process.env.APP_VARIANT = variant;
    try {
      return buildConfig({ config: {} } as Parameters<typeof buildConfig>[0]);
    } finally {
      delete process.env.APP_VARIANT;
    }
  }

  test("production: numo9:// scheme, applinks and verified App Links for app.numo9.ca", () => {
    const cfg = config("production");
    expect(cfg.scheme).toBe("numo9");
    expect(cfg.ios?.associatedDomains).toEqual(["applinks:app.numo9.ca"]);
    expect(cfg.android?.intentFilters).toEqual([
      {
        action: "VIEW",
        autoVerify: true,
        data: [
          { scheme: "https", host: "app.numo9.ca", pathPrefix: "/org/" },
          { scheme: "https", host: "app.numo9.ca", pathPrefix: "/o/" },
        ],
        category: ["BROWSABLE", "DEFAULT"],
      },
      OPEN_WITH_INTENT_FILTER, // Y-02-T31: "Open with Numo9" for PDFs and images
    ]);
    expect((cfg.extra as { linkHost: string }).linkHost).toBe("app.numo9.ca");
  });

  test("preview uses staging; development has no verified domain", () => {
    expect(config("preview").ios?.associatedDomains).toEqual(["applinks:staging.numo9.ca"]);
    expect(config("development").ios?.associatedDomains).toBeUndefined();
    expect(config("development").android?.intentFilters).toEqual([OPEN_WITH_INTENT_FILTER]);
    expect(LINK_HOSTS.development).toBeNull();
  });
});

describe("opening links", () => {
  test("an email link of the active organisation opens the record", async () => {
    useOrgStore.getState().setActiveOrg(birch.id, "owner");
    server.use(...shellEndpoints({ organisations: [birch, alder] }));
    const { session } = await signedInSession();
    const url = redirectLink(`https://app.numo9.ca/o/${birch.id}/purchases/bills/${BILL}`);
    const app = await renderApp({ session, initialUrl: url });

    await waitFor(() => expect(app.getPathname()).toBe(`/bills/${BILL}`));
    // Y-02-T25: the bill detail screen (placeholder until then).
    expect(await screen.findByTestId(/^bill-(loading|error|detail)$/)).toBeTruthy();
    expect(screen.queryByTestId("link-switch-confirm")).toBeNull();
  });

  test("a link of another organisation asks before switching", async () => {
    useOrgStore.getState().setActiveOrg(birch.id, "owner");
    server.use(...shellEndpoints({ organisations: [birch, alder] }));
    const { session } = await signedInSession();
    const app = await renderApp({
      session,
      initialUrl: `/org/${alder.id}/bills/${BILL}`,
    });

    const sheet = await screen.findByTestId("link-switch-confirm");
    expect(within(sheet).getByText("Switch to Alder Bakery?")).toBeTruthy();
    expect(useOrgStore.getState().activeOrgId).toBe(birch.id); // nothing switched yet

    await fireEvent.press(within(sheet).getByText("Switch to Alder Bakery"));
    await waitFor(() => expect(app.getPathname()).toBe(`/bills/${BILL}`));
    expect(useOrgStore.getState().activeOrgId).toBe(alder.id);
  });

  test("declining keeps the current organisation", async () => {
    useOrgStore.getState().setActiveOrg(birch.id, "owner");
    server.use(...shellEndpoints({ organisations: [birch, alder] }));
    const { session } = await signedInSession();
    const app = await renderApp({ session, initialUrl: `/org/${alder.id}/bills/${BILL}` });

    const sheet = await screen.findByTestId("link-switch-confirm");
    await fireEvent.press(within(sheet).getByText("Cancel"));
    await waitFor(() => expect(app.getPathname()).toBe("/home"));
    expect(useOrgStore.getState().activeOrgId).toBe(birch.id);
  });

  test("an organisation the person can't open: not found, never data", async () => {
    useOrgStore.getState().setActiveOrg(birch.id, "owner");
    server.use(...shellEndpoints({ organisations: [birch] }));
    const { session } = await signedInSession();
    await renderApp({ session, initialUrl: `/org/${ORG_IDS.cedar}/bills/${BILL}` });
    expect(await screen.findByTestId("not-found-state")).toBeTruthy();
    expect(useOrgStore.getState().activeOrgId).toBe(birch.id);
  });

  test("a pay stub link opens in the employee experience of a dual-role person", async () => {
    useOrgStore.getState().setActiveOrg(birch.id, "owner");
    server.use(...shellEndpoints({ organisations: [birch], employees: { [birch.id]: true } }));
    const { session } = await signedInSession();
    const app = await renderApp({ session, initialUrl: `/org/${birch.id}/pay-stubs/${BILL}` });
    await waitFor(() => expect(app.getPathname()).toBe(`/pay-stubs/${BILL}`));
    expect(useShellPrefs.getState().experienceByOrg[birch.id]).toBe("employee");
  });

  test("signed out: the link waits for sign-in, then opens", async () => {
    server.use(...shellEndpoints({ organisations: [birch] }));
    const { session } = createTestSession();
    await session.store.getState().restore();
    const url = redirectLink(`numo9://org/${birch.id}/bills/${BILL}`);
    const app = await renderApp({ session, initialUrl: url });
    await waitFor(() => expect(app.getPathname()).toBe("/sign-in"));
    expect(usePendingLink.getState().path).toBe(`/org/${birch.id}/bills/${BILL}`);

    // Signing in: the sign-in screen's outcome goes to "/" (useAuthNavigation), which opens the
    // remembered record.
    await act(async () => {
      session.store.setState({ status: "signedIn", email: "owner@birch.ca" });
      router.replace("/");
    });
    await waitFor(() => expect(app.getPathname()).toBe(`/bills/${BILL}`));
    expect(usePendingLink.getState().path).toBeNull();
  });

  test("a remembered link opens once the shell is ready", async () => {
    useOrgStore.getState().setActiveOrg(birch.id, "owner");
    server.use(...shellEndpoints({ organisations: [birch] }));
    usePendingLink.setState({ path: `/org/${birch.id}/invoices/${BILL}` });
    const { session } = await signedInSession();
    const app = await renderApp({ session });
    await waitFor(() => expect(app.getPathname()).toBe(`/invoices/${BILL}`));
    expect(usePendingLink.getState().path).toBeNull();
  });
});
