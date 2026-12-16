// Y-02-T48 — accessibility pass of every owner screen (Phase 7 §3.1 principle 9, §3.6).
//
// Each owner route is rendered in the real app (routes, providers, MSW fixtures) in en-CA and fr-CA,
// audited at the phone's 100 % and 200 % text size (src/test/a11y.ts): every touchable has a role,
// a label and a ≥ 44 pt target; no heading or amount is truncated; no text opts out of scaling or
// sits in a fixed-height box; every image / icon is decorative or labelled; every screen has a
// heading. Then the lint gate (eslint-plugin-react-native-a11y, 0 errors on app/ and src/), the
// design-token contrast pairs in light and dark, and reduce motion.
//
// The VoiceOver / TalkBack walkthrough itself needs a device: docs/mobile/a11y-walkthrough.md.
import { fireEvent, render, screen } from "@testing-library/react-native";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { AccessibilityInfo, Image, Pressable, Text as RNText, View } from "react-native";

import { colors } from "@/theme/tokens";
import { auditA11y, contrast, setFontScale } from "@/test/a11y";
import { ThemeProvider, useTheme } from "@/theme";
import { auditScreen, type Locale, type Opener, type ScreenCase } from "@/test/a11yHarness";
import { approvalsEndpoints, BILL_IDS, CLAIM_IDS } from "@/test/approvals";
import { fakeCaptureServices, resetCaptureServices } from "@/test/capture";
import {
  bankAccountsEndpoint,
  CHEQUING,
  formEndpoints,
  PETTY,
  registerEndpoint,
  VISA,
} from "@/test/fixtures/banking";
import { homeEndpoint, needsYouEndpoint, SECTIONS } from "@/test/fixtures/home";
import {
  CUSTOMER_IDS,
  editorEndpoints,
  editorRequests,
  emailDefaultsEndpoint,
} from "@/test/invoiceEditor";
import { INVOICE_IDS, invoiceDetail, invoiceEndpoints, invoiceListEndpoint } from "@/test/invoices";
import { BIRCH, entitlementsBody, entitlementsEndpoint, resetMoreState } from "@/test/more";
import { apiUrl, http, HttpResponse, server } from "@/test/msw";
import { setNetworkOnline } from "@/test/net";
import { ORG_IDS, organisation, renderApp, shellEndpoints, signedInSession } from "@/test/shell";
import { createSendQueue, setSendQueueForTests } from "@/queue";
import { useOrgStore } from "@/state";

import LOAN_FIXTURE from "../features/loans/__tests__/fixtures/loan-fixture.json";
import {
  A11Y_LINT_TARGETS,
  OWNER_FEATURES,
  captureItem,
  contactEndpoints,
  inventoryEndpoints,
  lintA11y,
  notificationEndpoints,
  quoteEndpoints,
  searchEndpoint,
  settingsEndpoints,
  subscriptionEndpoints,
  taxEndpoints,
  bankTransaction,
} from "@/test/a11yFixtures";

jest.mock("@/features/sales/invoices/device", () => ({
  copyText: jest.fn(async () => undefined),
  shareLink: jest.fn(async () => undefined),
  pdfFileName: (id: string, revision: number | null) => `${id}-r${revision ?? 0}.pdf`,
  savedPdf: jest.fn(() => null),
  savePdf: jest.fn(),
  openPdf: jest.fn(async () => undefined),
  sharePdf: jest.fn(async () => undefined),
  saveStatementPdf: jest.fn(),
  PDF_MIME: "application/pdf",
}));

jest.setTimeout(120_000);

const openOwner: Opener = async (url, handlers, locale) => {
  useOrgStore.getState().setActiveOrg(BIRCH.id, "owner");
  server.use(
    ...shellEndpoints({
      organisations: [BIRCH, organisation({ id: ORG_IDS.alder, name: "Alder Bakery" })],
    }),
    entitlementsEndpoint(entitlementsBody(OWNER_FEATURES)),
    ...handlers,
  );
  const { session } = await signedInSession();
  return renderApp({ session, initialUrl: url, locale });
};

const press = async (testID: string) =>
  fireEvent.press(await screen.findByTestId(testID, {}, { timeout: 10_000 }));

const LOAN_ID = (LOAN_FIXTURE.cards as { loans: { id: string }[] }).loans[0]!.id;

const loanHandlers = () => [
  http.get(apiUrl("/api/v1/mobile/loans"), () => HttpResponse.json(LOAN_FIXTURE.cards)),
  http.get(apiUrl("/api/v1/o/:org/finance/loans/:id"), () => HttpResponse.json(LOAN_FIXTURE.loan)),
  http.get(apiUrl("/api/v1/o/:org/finance/loans/:id/schedule"), () =>
    HttpResponse.json(LOAN_FIXTURE.schedule),
  ),
];

const salesHandlers = () => [
  invoiceListEndpoint(),
  ...editorEndpoints(editorRequests()),
  ...quoteEndpoints(),
];

export const OWNER_SCREENS: ScreenCase[] = [
  {
    name: "Home",
    url: "/home",
    ready: "bank-card",
    handlers: () => [homeEndpoint(BIRCH.id, SECTIONS), needsYouEndpoint()],
  },
  {
    name: "Organisation switcher sheet",
    url: "/home",
    ready: "bank-card",
    handlers: () => [homeEndpoint(BIRCH.id, SECTIONS), needsYouEndpoint()],
    then: () => press("org-switcher-button"),
  },
  { name: "Needs you", url: "/needs-you", handlers: () => [needsYouEndpoint()] },
  {
    name: "Bank accounts",
    url: "/banking",
    handlers: () => [bankAccountsEndpoint([CHEQUING, PETTY, VISA])],
  },
  {
    name: "Bank register",
    url: `/banking/${CHEQUING.id as string}`,
    handlers: () => [bankAccountsEndpoint([CHEQUING]), registerEndpoint(12)],
  },
  {
    name: "Bank transaction",
    url: "/bank-transactions/t-1",
    handlers: () => [
      http.get(apiUrl("/api/v1/o/:org/bank-transactions/:id"), () =>
        HttpResponse.json(bankTransaction()),
      ),
    ],
  },
  {
    name: "Spend money",
    url: "/spend-money",
    ready: "spend-money-form",
    handlers: () => [bankAccountsEndpoint([CHEQUING, PETTY]), ...formEndpoints()],
  },
  {
    name: "Receive money",
    url: "/receive-money",
    ready: "receive-money-form",
    handlers: () => [bankAccountsEndpoint([CHEQUING, PETTY]), ...formEndpoints()],
  },
  { name: "Sales — invoices", url: "/sales", ready: "invoices-list", handlers: salesHandlers },
  {
    name: "Sales — quotes",
    url: "/sales",
    ready: "invoices-list",
    handlers: salesHandlers,
    then: () => press("sales-sections-quotes"),
  },
  {
    name: "Sales — customers",
    url: "/sales",
    ready: "invoices-list",
    handlers: salesHandlers,
    then: () => press("sales-sections-customers"),
  },
  {
    name: "Quote",
    url: "/quotes/9a000000-0000-4000-8000-000000000002",
    handlers: () => quoteEndpoints(),
  },
  {
    name: "Customer card",
    url: `/customers/${CUSTOMER_IDS.maple}`,
    ready: "customer-balance",
    handlers: () => [...contactEndpoints(), invoiceListEndpoint()],
  },
  {
    name: "Invoice",
    url: `/invoices/${INVOICE_IDS.revised}`,
    ready: "invoice-detail",
    handlers: () => invoiceEndpoints(),
  },
  {
    name: "Invoice — more actions sheet",
    url: `/invoices/${INVOICE_IDS.revised}`,
    ready: "invoice-detail",
    handlers: () => invoiceEndpoints(),
    then: () => press("action-more"),
  },
  {
    name: "Invoice — revision history sheet",
    url: `/invoices/${INVOICE_IDS.revised}`,
    ready: "invoice-detail",
    handlers: () => invoiceEndpoints(),
    then: () => press("invoice-history"),
  },
  {
    name: "Invoice — send sheet",
    url: `/invoices/${INVOICE_IDS.draft}`,
    ready: "invoice-detail",
    handlers: () => [
      ...invoiceEndpoints({
        detail: invoiceDetail({
          id: INVOICE_IDS.draft,
          status: "draft",
          status_label: "Draft",
          number: "",
          number_display: "",
          revision: null,
        }),
      }),
      emailDefaultsEndpoint([]),
    ],
    then: async () => {
      await press("action-send");
      await screen.findByTestId("invoice-send");
    },
  },
  {
    name: "Superseded revision",
    url: `/invoices/${INVOICE_IDS.revised}/revisions/0`,
    handlers: () => invoiceEndpoints(),
  },
  {
    name: "Invoice PDF",
    url: `/invoices/${INVOICE_IDS.revised}/pdf`,
    ready: "pdf-card",
    handlers: () => invoiceEndpoints(),
  },
  {
    name: "New invoice",
    url: "/invoices/new",
    ready: "invoice-create",
    handlers: () => [...editorEndpoints(editorRequests()), ...invoiceEndpoints()],
  },
  {
    name: "Edit / revise invoice",
    url: `/invoices/${INVOICE_IDS.revised}/edit`,
    ready: "invoice-edit",
    handlers: () => [...editorEndpoints(editorRequests()), ...invoiceEndpoints()],
  },
  {
    name: "Capture hub",
    url: "/capture",
    ready: "capture-hub",
    before: () => void fakeCaptureServices(),
  },
  {
    name: "Capture review",
    url: `/captures/${captureItem().id}`,
    ready: "capture-review",
    handlers: () => [
      http.get(apiUrl("/api/v1/o/:org/capture/items/:id"), () => HttpResponse.json(captureItem())),
      http.get(apiUrl("/api/v1/o/:org/contacts"), () =>
        HttpResponse.json({ results: [], count: 0 }),
      ),
      http.get(apiUrl("/api/v1/o/:org/bills"), () => HttpResponse.json({ results: [] })),
    ],
  },
  {
    name: "Approvals",
    url: "/approvals",
    handlers: () => approvalsEndpoints().handlers,
  },
  {
    name: "Bill approval",
    url: `/bills/${BILL_IDS.within}`,
    ready: "bill-detail",
    handlers: () => approvalsEndpoints().handlers,
  },
  {
    name: "Expense claim approval",
    url: `/expense-claims/${CLAIM_IDS.theirs}`,
    handlers: () => approvalsEndpoints().handlers,
  },
  { name: "More", url: "/more" },
  { name: "Tax payments", url: "/tax-payments", ready: "tax-owing", handlers: taxEndpoints },
  {
    name: "Tax payment",
    url: "/tax-payments/33333333-0000-4000-8000-000000000002",
    ready: "tax-payment-summary",
    handlers: taxEndpoints,
  },
  { name: "Loans", url: "/loans", handlers: loanHandlers },
  { name: "Loan", url: `/loans/${LOAN_ID}`, ready: "loan-totals", handlers: loanHandlers },
  { name: "Best sellers", url: "/inventory/insights", handlers: inventoryEndpoints },
  { name: "Reorder", url: "/inventory/reorder", handlers: inventoryEndpoints },
  {
    name: "Subscription",
    url: "/subscription",
    ready: "subscription-package",
    handlers: subscriptionEndpoints,
  },
  {
    name: "What's in my package",
    url: "/subscription/features",
    ready: "matrix-product-accounting",
    handlers: subscriptionEndpoints,
  },
  {
    name: "Notifications",
    url: "/notifications",
    ready: "notification-n-bill",
    handlers: notificationEndpoints,
  },
  {
    name: "Search",
    url: "/search",
    handlers: () => [searchEndpoint()],
    then: async () => {
      fireEvent.changeText(await screen.findByTestId("search-field"), "cedar");
      await screen.findByTestId("search-group-journals", {}, { timeout: 10_000 });
    },
  },
  { name: "Settings", url: "/settings", handlers: settingsEndpoints },
  {
    name: "Notification settings",
    url: "/settings/notifications",
    handlers: () => [...notificationEndpoints(), ...settingsEndpoints()],
  },
  {
    name: "Delete my account",
    url: "/settings/delete-account",
    handlers: settingsEndpoints,
  },
  { name: "Waiting to send", url: "/queue" },
];

const LOCALES: Locale[] = ["en-CA", "fr-CA"];

beforeEach(() => {
  resetMoreState();
  setNetworkOnline(true);
  // A fresh send queue per screen (drafts, uploads); disposed after — no retry timer survives.
  setSendQueueForTests(createSendQueue({ baseDelayMs: 5, maxDelayMs: 20, random: () => 0 }));
});
afterEach(() => {
  setSendQueueForTests(null);
  resetCaptureServices();
});

describe.each(OWNER_SCREENS.map((c) => [c.name, c] as const))("%s", (_name, c) => {
  test.each(LOCALES)("%s at 100 %% and 200 %% text", async (locale) => {
    const result = await auditScreen(c, { locale, open: openOwner });
    expect(result.unhandled).toEqual([]);
    expect(result.findings).toEqual([]);
    expect(result.headings.length).toBeGreaterThan(0);
  });
});

test("eslint-plugin-react-native-a11y: 0 errors in app/ and src/", async () => {
  const problems = await lintA11y(A11Y_LINT_TARGETS);
  expect(problems).toEqual([]);
});

test("every design-token contrast pair holds in light and dark (WCAG AA)", () => {
  const pairsJson = join(
    __dirname,
    "..",
    "..",
    "..",
    "packages",
    "ui",
    "tokens",
    "contrast-pairs.json",
  );
  const { pairs, minRatio } = JSON.parse(readFileSync(pairsJson, "utf8")) as {
    minRatio: number;
    pairs: { foreground: string; background: string; minRatio?: number }[];
  };
  // The focus ring is drawn outside the control on the page surface (see tokens.test.ts).
  const exempt = new Set(["semantic.border.focus|semantic.surface.accent"]);
  for (const scheme of ["light", "dark"] as const) {
    const pick = (path: string) => {
      const [, group, key] = path.split(".") as [string, string, string];
      return (colors[scheme] as unknown as Record<string, Record<string, string>>)[group]![key]!;
    };
    const failing = pairs
      .filter((p) => !exempt.has(`${p.foreground}|${p.background}`))
      .map((p) => ({ scheme, ...p, ratio: contrast(pick(p.foreground), pick(p.background)) }))
      .filter((p) => p.ratio < Math.max(minRatio, p.minRatio ?? 0));
    expect(failing).toEqual([]);
  }
});

function modalAnimations(): string[] {
  const out: string[] = [];
  const walk = (n: { type: string; props: Record<string, unknown>; children: unknown[] }) => {
    if (/Modal/.test(n.type) && n.props.visible !== false) out.push(String(n.props.animationType));
    for (const c of n.children) if (typeof c !== "string") walk(c as typeof n);
  };
  if (screen.root) walk(screen.root as never);
  return out;
}

test("reduce motion: a sheet appears without sliding", async () => {
  const sheet = {
    ...OWNER_SCREENS.find((s) => s.name === "Organisation switcher sheet")!,
    keepMounted: true,
  };
  await auditScreen(sheet, { locale: "en-CA", open: openOwner });
  expect(modalAnimations()).toContain("slide");

  jest.spyOn(AccessibilityInfo, "isReduceMotionEnabled").mockResolvedValue(true);
  await auditScreen(sheet, { locale: "en-CA", open: openOwner });
  expect(modalAnimations().length).toBeGreaterThan(0);
  expect(modalAnimations().every((a) => a === "none")).toBe(true);
});

test("the audit itself catches each kind of problem (and passes a correct control)", async () => {
  await render(
    <View>
      <Pressable
        testID="no-role"
        accessibilityLabel="Open"
        style={{ minHeight: 44 }}
        onPress={() => undefined}
      />
      <Pressable
        testID="no-label"
        accessibilityRole="button"
        style={{ minHeight: 44 }}
        onPress={() => undefined}
      />
      <Pressable
        testID="small"
        accessibilityRole="button"
        accessibilityLabel="Tiny"
        style={{ height: 30, width: 30 }}
        onPress={() => undefined}
      />
      <Pressable
        testID="ok"
        accessibilityRole="button"
        accessibilityLabel="Fine"
        hitSlop={4}
        style={{ minHeight: 40, minWidth: 40 }}
        onPress={() => undefined}
      />
      <RNText numberOfLines={1} accessibilityLabel="ten dollars">
        $10.00
      </RNText>
      <RNText numberOfLines={1} accessibilityRole="header">
        Invoices
      </RNText>
      <RNText allowFontScaling={false}>Fixed size</RNText>
      <View style={{ height: 40 }}>
        <RNText>Clipped at 200 %</RNText>
      </View>
      <Image source={{ uri: "file:///x.png" }} />
      <Image source={{ uri: "file:///y.png" }} accessible={false} />
    </View>,
  );
  const rules = auditA11y(screen.root).map((f) => `${f.rule} ${f.element.split(" ")[0]}`);
  expect(rules).toEqual([
    "role View#no-role",
    "label View#no-label",
    "target View#small",
    "truncate Text",
    "truncate Text",
    "scale Text",
    "clip View",
    "image Image",
  ]);
});

test("the 200 % run really changes the phone's text size seen by the theme", async () => {
  function Probe() {
    return <RNText testID="scale">{String(useTheme().fontScale)}</RNText>;
  }
  await setFontScale(1);
  await render(
    <ThemeProvider>
      <Probe />
    </ThemeProvider>,
  );
  expect(screen.getByTestId("scale")).toHaveTextContent("1");
  await setFontScale(2);
  expect(screen.getByTestId("scale")).toHaveTextContent("2");
  await setFontScale(1);
});
