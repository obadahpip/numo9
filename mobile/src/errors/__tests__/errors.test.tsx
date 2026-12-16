/**
 * Y-01-T32: requesting a gated endpoint shows the "Included in Payroll" card (product name from
 * the 402 response, never a redirect); 403 / 404 / other errors map to their states; the global
 * boundary shows "Try again" + Ref and reports to telemetry. RNTL + MSW.
 */
import { fireEvent, screen } from "@testing-library/react-native";
import { useEffect, useState } from "react";
import { Text } from "react-native";

import { NotFoundError, unwrap } from "@/api";
import { createTestApiClient } from "@/test/api";
import { apiUrl, http, HttpResponse, server } from "@/test/msw";
import { renderWithProviders } from "@/test/render";
import * as telemetry from "@/telemetry";
import type { MobileLocale } from "@/i18n";

import NotFoundRoute from "../../../app/+not-found";
import {
  AppErrorBoundary,
  isUnexpectedError,
  QueryErrorView,
  renderApiError,
  RouteErrorBoundary,
} from "..";

const mockRouter = { push: jest.fn(), replace: jest.fn(), back: jest.fn(), navigate: jest.fn() };
jest.mock("expo-router", () => ({ useRouter: () => mockRouter }));
jest.mock("@/telemetry", () => ({
  ...jest.requireActual<object>("@/telemetry"),
  reportError: jest.fn(() => null),
}));

const ORG = "3f2a9c1e-7b4d-4e8f-9a01-5c6d7e8f9012";
const REGISTER = "/api/v1/o/{org}/payroll/reports/register";

afterEach(() => {
  jest.clearAllMocks();
  jest.restoreAllMocks();
});

/** A screen that loads the payroll register the way feature screens will. */
function PayrollRegister({ onOpenWeb }: { onOpenWeb?: (url: string) => void }) {
  const [error, setError] = useState<unknown>(null);
  const [loaded, setLoaded] = useState(false);
  useEffect(() => {
    const api = createTestApiClient();
    unwrap(api.GET(REGISTER, { params: { path: { org: ORG } } })).then(
      () => setLoaded(true),
      setError,
    );
  }, []);
  if (error) return <QueryErrorView error={error} org={ORG} onOpenWeb={onOpenWeb} />;
  return <Text>{loaded ? "Register" : "Loading"}</Text>;
}

function serve402(productName: string, detail: string) {
  server.use(
    http.get(apiUrl(`/api/v1/o/${ORG}/payroll/reports/register`), () =>
      HttpResponse.json(
        {
          code: "entitlement.feature_not_in_package",
          detail,
          feature: "payroll.reports.read",
          product: "payroll",
          product_name: productName,
          packages: [{ code: "complete", name: "Complete" }],
        },
        { status: 402, headers: { "X-Request-ID": "mob-00000000000000ab" } },
      ),
    ),
  );
}

describe("gated endpoint (acceptance)", () => {
  test.each<[MobileLocale, string, string]>([
    ["en-CA", "Payroll", "Included in Payroll"],
    ["fr-CA", "Paie", "Inclus dans Paie"],
  ])(
    "%s: 402 shows the GatedCard naming the product, no web link (store A8 / G7), never redirects",
    async (locale, name, title) => {
      serve402(name, `Pay registers are part of ${name}.`);
      const opened: string[] = [];
      await renderWithProviders(<PayrollRegister onOpenWeb={(url) => opened.push(url)} />, {
        locale,
      });
      expect(await screen.findByText(title)).toBeTruthy();
      expect(screen.getByTestId("gated-card")).toBeTruthy();
      expect(screen.queryByText("Register")).toBeNull();
      for (const fn of Object.values(mockRouter)) expect(fn).not.toHaveBeenCalled();
      // Store rules (App Store 3.1.1 / 3.1.3, Play payments): no button, link or web page.
      expect(screen.queryByRole("button")).toBeNull();
      expect(screen.queryByRole("link")).toBeNull();
      expect(
        screen.getByText(
          locale === "en-CA"
            ? "Ask your organisation's owner to add it."
            : "Demandez au propriétaire de votre organisation de l’ajouter.",
        ),
      ).toBeTruthy();
      expect(opened).toEqual([]);
    },
  );

  test("read-only organisation: the reason, ask the owner, no web link, no redirect", async () => {
    server.use(
      http.get(apiUrl(`/api/v1/o/${ORG}/payroll/reports/register`), () =>
        HttpResponse.json(
          {
            code: "entitlement.organisation_read_only",
            detail: "The last payment failed.",
            reason: "payment_failed",
          },
          { status: 402 },
        ),
      ),
    );
    await renderWithProviders(<PayrollRegister />);
    expect(await screen.findByText("This organisation is read-only")).toBeTruthy();
    expect(
      screen.getByText(
        /^The last payment failed\. You can still view everything\. Ask your organisation's owner/,
      ),
    ).toBeTruthy();
    expect(screen.queryByRole("button")).toBeNull();
    expect(mockRouter.replace).not.toHaveBeenCalled();
  });
});

test("403 shows the backend's reason with a Ref code", async () => {
  server.use(
    http.get(apiUrl(`/api/v1/o/${ORG}/payroll/reports/register`), () =>
      HttpResponse.json(
        {
          code: "permission.denied",
          detail: "You can approve bills up to $5,000.00.",
          explain: { limit: "5000.00" },
        },
        { status: 403, headers: { "X-Request-ID": "mob-00000000000000cd" } },
      ),
    ),
  );
  await renderWithProviders(<PayrollRegister />);
  expect(await screen.findByText("You don't have access to this")).toBeTruthy();
  expect(
    screen.getByText(
      "You can approve bills up to $5,000.00. Ask an owner or admin if you need it.",
    ),
  ).toBeTruthy();
  expect(screen.getByText(/^Ref: [0-9A-F]{4}$/)).toBeTruthy();
});

test("404 (also another organisation's record): 'Not found in this organisation', no data", async () => {
  server.use(
    http.get(apiUrl(`/api/v1/o/${ORG}/payroll/reports/register`), () =>
      HttpResponse.json(
        { code: "not_found", detail: "Not found.", employee: "Jane Roe" },
        { status: 404 },
      ),
    ),
  );
  await renderWithProviders(<PayrollRegister />, { locale: "fr-CA" });
  expect(await screen.findByText("Introuvable dans cette organisation")).toBeTruthy();
  expect(screen.queryByText(/Jane Roe/)).toBeNull();
  expect(screen.queryByText("Not found.")).toBeNull();
});

test.each([
  [500, "Numo9 couldn't finish this", true],
  [409, "This was changed by someone else", false],
  [401, "Your session ended", false],
])("HTTP %i → %s (reported: %s), with Try again", async (status, title, reported) => {
  const report = jest.mocked(telemetry.reportError);
  const onRetry = jest.fn();
  const api = createTestApiClient({
    tokens: {
      getAccessToken: async () => "t",
      refresh: async () => null,
      onAuthFailure: () => undefined,
    },
  });
  server.use(
    http.get(apiUrl("/api/v1/me"), () => HttpResponse.json({ detail: "x", code: "c" }, { status })),
  );
  const error = await unwrap(api.GET("/api/v1/me")).catch((e: unknown) => e);
  await renderWithProviders(<>{renderApiError(error, { onRetry })}</>);
  expect(screen.getByText(title)).toBeTruthy();
  await fireEvent.press(screen.getByRole("button", { name: "Try again" }));
  expect(onRetry).toHaveBeenCalled();
  expect(report).toHaveBeenCalledTimes(reported ? 1 : 0);
});

test("network failure and unknown errors", async () => {
  server.use(http.get(apiUrl("/api/v1/me"), () => HttpResponse.error()));
  const error = await unwrap(createTestApiClient().GET("/api/v1/me")).catch((e: unknown) => e);
  await renderWithProviders(<QueryErrorView error={error} />);
  expect(screen.getByText("No connection")).toBeTruthy();
  expect(isUnexpectedError(error)).toBe(false);
  expect(isUnexpectedError(new TypeError("x"))).toBe(true);
  await renderWithProviders(<QueryErrorView error={new TypeError("boom")} />);
  expect(screen.getByText("This didn't load")).toBeTruthy();
});

describe("AppErrorBoundary", () => {
  function Bomb({ explode }: { explode: { current: boolean } }) {
    if (explode.current) throw new TypeError("Cannot read property 'total' of undefined");
    return <Text>Home</Text>;
  }

  test("a render crash shows Try again + Ref (from the Sentry event id) and is reported", async () => {
    jest.spyOn(console, "error").mockImplementation(() => undefined);
    const report = jest.fn(() => "0123456789abcdef0123456789abcdef");
    const onReset = jest.fn();
    const explode = { current: true };
    await renderWithProviders(
      <AppErrorBoundary report={report} onReset={onReset}>
        <Bomb explode={explode} />
      </AppErrorBoundary>,
    );
    expect(screen.getByText("This screen hit a problem")).toBeTruthy();
    expect(report).toHaveBeenCalledWith(expect.any(TypeError), expect.anything());
    expect(screen.getByTestId("crash-screen-ref")).toHaveTextContent(/^Ref: [0-9A-F]{4}$/);
    explode.current = false;
    await fireEvent.press(screen.getByRole("button", { name: "Try again" }));
    expect(screen.getByText("Home")).toBeTruthy();
    expect(onReset).toHaveBeenCalled();
  });

  test("an API error thrown in render shows its state and is not reported as a crash", async () => {
    jest.spyOn(console, "error").mockImplementation(() => undefined);
    const report = jest.fn(() => null);
    function Thrower(): never {
      throw new NotFoundError({
        status: 404,
        code: "not_found",
        message: "Not found.",
        reference: null,
        body: {},
      });
    }
    await renderWithProviders(
      <AppErrorBoundary report={report}>
        <Thrower />
      </AppErrorBoundary>,
    );
    expect(screen.getByText("Not found in this organisation")).toBeTruthy();
    expect(report).not.toHaveBeenCalled();
  });

  test("Expo Router per-route boundary", async () => {
    const retry = jest.fn(async () => undefined);
    await renderWithProviders(<RouteErrorBoundary error={new Error("x")} retry={retry} />, {
      locale: "fr-CA",
    });
    expect(screen.getByText("Cet écran a rencontré un problème")).toBeTruthy();
    await fireEvent.press(screen.getByRole("button", { name: "Réessayer" }));
    expect(retry).toHaveBeenCalled();
  });
});

test("app/+not-found.tsx: unknown route → 'Go to Home'", async () => {
  await renderWithProviders(<NotFoundRoute />);
  expect(screen.getByText("We can't find this page")).toBeTruthy();
  await fireEvent.press(screen.getByRole("button", { name: "Go to Home" }));
  expect(mockRouter.replace).toHaveBeenCalledWith("/");
});
