// Y-03-T05…T09 — the Pay tab and the stub / slip screens through the real routes (RNTL + MSW):
// stubs grouped by year with net pay and pay date; the stub detail's figures equal the API
// (tie-out: every item, YTD, employer contribution, totals) and screenshots are blocked; the PDF
// is saved on the phone and opens / shares without a connection afterwards; slips by tax year with
// "Amended" and the "will be here by Feb 28" message for an unissued year; the slip boxes equal the
// API; loading, empty, error-with-retry and fr-CA states.
import { configure, fireEvent, screen, waitFor, within } from "@testing-library/react-native";
import { onlineManager } from "@tanstack/react-query";
import * as ScreenCapture from "expo-screen-capture";

import { useShellPrefs } from "@/shell";
import { useOrgStore } from "@/state";
import {
  EMPLOYEE_ORG,
  SLIP_AMENDED,
  SLIP_ID,
  STUB_2025,
  STUB_ID,
  employeeEndpoints,
  renderEmployeeApp,
  slipDetail,
  stubDetail,
} from "@/test/employee";
import { resetMockMMKV } from "@/test/mmkv";
import { apiUrl, http, HttpResponse, server } from "@/test/msw";
import { goOnline } from "@/test/net";

import { setPdfDevice, slipBoxes, stubSections, type PdfDevice } from "..";

// The whole app renders per test (real routes): give the shared CI cores time.
configure({ asyncUtilTimeout: 10_000 });
jest.setTimeout(60_000);

jest.mock("expo-screen-capture", () => ({
  preventScreenCaptureAsync: jest.fn(async () => undefined),
  allowScreenCaptureAsync: jest.fn(async () => undefined),
  enableAppSwitcherProtectionAsync: jest.fn(async () => undefined),
  disableAppSwitcherProtectionAsync: jest.fn(async () => undefined),
  addScreenshotListener: jest.fn(() => ({ remove: jest.fn() })),
}));

function fakeDevice() {
  const files = new Map<string, string>();
  const calls: { download: string[]; share: string[]; open: string[] } = {
    download: [],
    share: [],
    open: [],
  };
  const device: PdfDevice = {
    savedUri: (org, name) => files.get(`${org}/${name}`) ?? null,
    download: async (url, org, name) => {
      calls.download.push(url);
      const uri = `file:///documents/${org}/${name}`;
      files.set(`${org}/${name}`, uri);
      return uri;
    },
    share: async (uri) => void calls.share.push(uri),
    open: async (uri) => void calls.open.push(uri),
  };
  return { device, files, calls };
}

let previous: PdfDevice;
let fake: ReturnType<typeof fakeDevice>;

beforeEach(() => {
  resetMockMMKV();
  useOrgStore.getState().clear();
  useShellPrefs.getState().clear();
  fake = fakeDevice();
  previous = setPdfDevice(fake.device);
  server.use(...employeeEndpoints());
});

afterEach(async () => {
  setPdfDevice(previous);
  await goOnline(true);
  onlineManager.setOnline(true); // the next test's app starts online
  jest.clearAllMocks();
});

describe("pay stubs list (Y-03-T05)", () => {
  test("grouped by year, newest first, with the pay date and the net pay", async () => {
    await renderEmployeeApp("/pay");
    const y2026 = await screen.findByTestId("stubs-year-2026");
    const y2025 = screen.getByTestId("stubs-year-2025");
    expect(within(y2026).getByText("December 18, 2026")).toBeTruthy();
    expect(within(y2026).getByText("December 4, 2026")).toBeTruthy();
    expect(within(y2026).getByText("$2,047.38")).toBeTruthy();
    expect(within(y2026).getByText("Corrected")).toBeTruthy(); // re-issued stub
    expect(within(y2025).getByText("December 19, 2025")).toBeTruthy();
    expect(within(y2025).getByText("$1,980.00")).toBeTruthy();
    // the list equals the API: 3 stubs, each in its year
    expect(screen.getAllByTestId(/^stub-row-[0-9a-f-]+$/)).toHaveLength(3);
    expect(within(y2025).getByTestId(`stub-row-${STUB_2025}`)).toBeTruthy();
  });

  test("tapping a stub opens its detail", async () => {
    const app = await renderEmployeeApp("/pay");
    await fireEvent.press(await screen.findByTestId(`stub-row-${STUB_ID}`));
    await waitFor(() => expect(app.getPathname()).toBe(`/pay-stubs/${STUB_ID}`));
  });

  test("no stub yet: an explanation, not an error", async () => {
    server.use(
      http.get(apiUrl("/api/v1/me/employee/pay-stubs"), () =>
        HttpResponse.json({ years: [], results: [] }),
      ),
    );
    await renderEmployeeApp("/pay");
    expect(await screen.findByTestId("stubs-empty")).toBeTruthy();
    expect(screen.getByText("No pay stubs yet")).toBeTruthy();
  });

  test("a failed load shows the error with Try again, which reloads", async () => {
    let fixed = false;
    server.use(
      http.get(apiUrl("/api/v1/me/employee/pay-stubs"), () =>
        fixed
          ? HttpResponse.json({ years: [], results: [] })
          : HttpResponse.json({ detail: "Down", code: "server_error" }, { status: 503 }),
      ),
    );
    await renderEmployeeApp("/pay");
    const retry = await screen.findByText("Try again", {}, { timeout: 20_000 });
    fixed = true;
    await fireEvent.press(retry);
    expect(await screen.findByTestId("stubs-empty")).toBeTruthy();
  });
});

describe("pay stub detail (Y-03-T06) — tie-out with the API", () => {
  test("every figure on screen equals the API's", async () => {
    await renderEmployeeApp(`/pay-stubs/${STUB_ID}`);
    await screen.findByTestId("stub-detail");
    const api = stubDetail();
    expect(screen.getByTestId("stub-net")).toHaveTextContent("$2,047.38");
    const money = (value: string) =>
      `$${Number(value).toLocaleString("en-CA", { minimumFractionDigits: 2 })}`;
    let checked = 0;
    for (const section of stubSections(api as never)) {
      for (const row of section.rows) {
        const id = `${row.kind}-${row.code}`;
        expect(screen.getByTestId(`stub-amount-${id}`)).toHaveTextContent(money(row.amount!));
        expect(screen.getByTestId(`stub-ytd-${id}`)).toHaveTextContent(money(row.ytd!));
        checked += 1;
      }
    }
    expect(checked).toBe(2 + 1 + 5 + 2); // earnings, benefit, statutory, employer
    expect(screen.getByTestId("stub-total-gross-amount")).toHaveTextContent("$2,615.38");
    expect(screen.getByTestId("stub-total-gross-ytd")).toHaveTextContent("$62,769.12");
    expect(screen.getByTestId("stub-total-deductions-amount")).toHaveTextContent("$568.00");
    expect(screen.getByTestId("stub-total-deductions-ytd")).toHaveTextContent("$13,632.00");
    expect(screen.getByTestId("stub-total-net-ytd")).toHaveTextContent("$49,137.12");
    // the deductions on screen add up to the register's total (integer cents)
    const deductions = stubSections(api as never).find((s) => s.key === "deductions")!;
    const cents = deductions.rows.reduce((t, r) => t + Math.round(Number(r.amount) * 100), 0);
    expect(cents).toBe(56800);
  });

  test("statutory names (CPP, CPP2, EI, federal / provincial tax) and employer contributions", async () => {
    await renderEmployeeApp(`/pay-stubs/${STUB_ID}`);
    const deductions = await screen.findByTestId("stub-section-deductions");
    for (const name of [
      "CPP",
      "CPP2 (second additional CPP)",
      "EI",
      "Federal income tax",
      "Provincial income tax",
    ]) {
      expect(within(deductions).getByText(name)).toBeTruthy();
    }
    const employer = screen.getByTestId("stub-section-employer");
    expect(within(employer).getByText("Paid by your employer")).toBeTruthy();
    expect(within(employer).getByText("CPP (employer share)")).toBeTruthy();
    expect(within(employer).getByText("EI (employer share)")).toBeTruthy();
    expect(screen.getByText("Taxable benefits")).toBeTruthy();
    expect(screen.getByText("Deposited to •••521")).toBeTruthy();
    expect(screen.getByText("2.00 × 50.0000")).toBeTruthy();
  });

  test("Québec stub: QPP and QPIP", async () => {
    server.use(
      http.get(apiUrl("/api/v1/me/employee/pay-stubs/:id"), () =>
        HttpResponse.json(
          stubDetail({
            deductions: [
              {
                code: "qpp",
                kind: "statutory",
                label: "qpp",
                quantity: null,
                rate: null,
                amount: "160.00",
              },
              {
                code: "qpip",
                kind: "statutory",
                label: "qpip",
                quantity: null,
                rate: null,
                amount: "12.30",
              },
              {
                code: "quebec_tax",
                kind: "statutory",
                label: "qc",
                quantity: null,
                rate: null,
                amount: "200.00",
              },
            ],
          }),
        ),
      ),
    );
    await renderEmployeeApp(`/pay-stubs/${STUB_ID}`);
    const deductions = await screen.findByTestId("stub-section-deductions");
    expect(within(deductions).getByText("QPP")).toBeTruthy();
    expect(within(deductions).getByText("QPIP")).toBeTruthy();
    expect(within(deductions).getByText("Québec income tax")).toBeTruthy();
  });

  test("screenshots are blocked while the stub is open", async () => {
    const app = await renderEmployeeApp(`/pay-stubs/${STUB_ID}`);
    await screen.findByTestId("stub-detail");
    expect(ScreenCapture.preventScreenCaptureAsync).toHaveBeenCalled();
    await app.unmount();
    expect(ScreenCapture.allowScreenCaptureAsync).toHaveBeenCalled();
  });

  test("another employee's stub: not found, no figures", async () => {
    await renderEmployeeApp("/pay-stubs/5a0b1c2d-0000-4000-8000-0000000000ff");
    expect(await screen.findByTestId("not-found-state")).toBeTruthy();
    expect(screen.queryByTestId("stub-net")).toBeNull();
  });
});

describe("pay stub PDF (Y-03-T07)", () => {
  test("saved on the phone, then opens and shares without a connection", async () => {
    let links = 0;
    server.use(
      http.get(apiUrl("/api/v1/me/employee/pay-stubs/:id/pdf"), ({ request }) => {
        links += 1;
        expect(new URL(request.url).searchParams.get("download")).toBe("true");
        return HttpResponse.json({
          url: "https://files.numo9.test/stub.pdf?sig=1",
          expires_at: "2026-12-16T15:05:00Z",
          name: "pay-stub.pdf",
          version: 1,
        });
      }),
    );
    await renderEmployeeApp(`/pay-stubs/${STUB_ID}`);
    await fireEvent.press(await screen.findByTestId("stub-pdf-save"));
    expect(await screen.findByTestId("stub-pdf-saved")).toBeTruthy();
    expect(fake.calls.download).toEqual(["https://files.numo9.test/stub.pdf?sig=1"]);
    expect([...fake.files.keys()]).toEqual([`${EMPLOYEE_ORG.id}/pay-stub-${STUB_ID}-v1.pdf`]);

    await goOnline(false);
    await fireEvent.press(screen.getByTestId("stub-pdf-open"));
    await waitFor(() => expect(fake.calls.open).toHaveLength(1));
    await fireEvent.press(screen.getByTestId("stub-pdf-share"));
    await waitFor(() => expect(fake.calls.share).toHaveLength(1));
    expect(fake.calls.share[0]).toBe(fake.calls.open[0]);
    expect(links).toBe(1); // the saved copy: no second download
  });

  test("offline before saving: Save says it needs the connection", async () => {
    await renderEmployeeApp(`/pay-stubs/${STUB_ID}`);
    await screen.findByTestId("stub-pdf-save");
    await goOnline(false);
    await waitFor(() => expect(screen.getByTestId("stub-pdf-save")).toBeDisabled());
    expect(
      screen.getAllByText("Needs connection", { includeHiddenElements: true }).length,
    ).toBeGreaterThan(0);
    expect(fake.calls.download).toEqual([]);
  });

  test("a stub without its PDF yet says the figures are the official ones", async () => {
    server.use(
      http.get(apiUrl("/api/v1/me/employee/pay-stubs/:id"), () =>
        HttpResponse.json(stubDetail({ pdf_available: false })),
      ),
    );
    await renderEmployeeApp(`/pay-stubs/${STUB_ID}`);
    expect(await screen.findByTestId("stub-pdf-unavailable")).toBeTruthy();
    expect(
      screen.getByText(
        "The PDF isn't available right now. The figures on screen are the official ones.",
      ),
    ).toBeTruthy();
  });
});

describe("tax slips (Y-03-T08, T09)", () => {
  async function openSlips() {
    await renderEmployeeApp("/pay");
    await fireEvent.press(await screen.findByText("Tax slips"));
    return screen.findByTestId("slips-year-2026");
  }

  test("by tax year, Amended label, and the availability message for an unissued year", async () => {
    const unissued = await openSlips();
    expect(within(unissued).getByText("Tax year 2026")).toBeTruthy();
    expect(
      within(unissued).getByText("Your 2026 tax slips will be here by February 28, 2027."),
    ).toBeTruthy();
    expect(screen.queryByTestId("slips-empty")).toBeNull(); // a message, not an empty error
    const y2025 = screen.getByTestId("slips-year-2025");
    expect(within(y2025).getByText("T4 slip")).toBeTruthy();
    expect(within(y2025).getByText("Statement of Remuneration Paid")).toBeTruthy();
    expect(within(y2025).queryByText("Amended")).toBeNull();
    expect(screen.getByTestId(`slip-amended-${SLIP_AMENDED}`)).toHaveTextContent("Amended");
  });

  test("slip detail: the boxes equal the API, with the PDF", async () => {
    await renderEmployeeApp(`/slips/${SLIP_ID}`);
    await screen.findByTestId("slip-detail");
    const api = slipDetail();
    const boxes = slipBoxes(api as never);
    expect(boxes.map((b) => b.box)).toEqual(["14", "16", "18", "22", "29", "54"]);
    for (const box of boxes) {
      const row = screen.getByTestId(`slip-box-${box.box}`);
      expect(within(row).getByText(box.label)).toBeTruthy();
      if (box.amount !== null) {
        const shown = screen.getByTestId(`slip-box-${box.box}-amount`);
        const value = Number(box.amount).toLocaleString("en-CA", { minimumFractionDigits: 2 });
        expect(shown).toHaveTextContent(`$${value}`);
      }
    }
    expect(screen.getByTestId("slip-box-54-text")).toHaveTextContent("123456789RP0001");
    expect(ScreenCapture.preventScreenCaptureAsync).toHaveBeenCalled();
    await fireEvent.press(screen.getByTestId("slip-pdf-share")); // not saved yet: download, then share
    await waitFor(() => expect(fake.calls.share).toHaveLength(1));
    expect(fake.calls.download).toEqual([`https://files.numo9.test/slip-${SLIP_ID}.pdf?sig=1`]);
  });

  test("an amended slip says it replaces the earlier one; an RL-1 has no PDF here", async () => {
    server.use(
      http.get(apiUrl("/api/v1/me/employee/slips/:id"), () =>
        HttpResponse.json(
          slipDetail({
            slip_type: "rl1",
            amended: true,
            report_type: "amended",
            pdf_available: false,
          }),
        ),
      ),
    );
    await renderEmployeeApp(`/slips/${SLIP_ID}`);
    expect(await screen.findByTestId("slip-amended")).toBeTruthy();
    expect(
      screen.getByText("This slip replaces the one you received earlier. Use this one."),
    ).toBeTruthy();
    expect(screen.getByTestId("slip-pdf-unavailable")).toBeTruthy();
  });

  test("no slip at all yet: the explanation", async () => {
    server.use(
      http.get(apiUrl("/api/v1/me/employee/slips"), () =>
        HttpResponse.json({ years: [], results: [] }),
      ),
    );
    await renderEmployeeApp("/pay");
    await fireEvent.press(await screen.findByText("Tax slips"));
    expect(await screen.findByTestId("slips-empty")).toBeTruthy();
  });
});

test("fr-CA: talon de paie, feuillet T4, dates and amounts in French", async () => {
  await renderEmployeeApp("/pay", "fr-CA");
  await screen.findByTestId("stubs-year-2026");
  expect(await screen.findByText("Talons de paie")).toBeTruthy();
  expect(screen.getByText("18 décembre 2026")).toBeTruthy();
  expect(screen.getByText("2 047,38 $")).toBeTruthy();
  await fireEvent.press(screen.getByText("Feuillets fiscaux"));
  expect(await screen.findAllByText("Feuillet T4")).toHaveLength(2); // 2025 and 2024 (modifié)
  expect(screen.getByText("Modifié")).toBeTruthy();
  expect(
    screen.getByText("Vos feuillets fiscaux de 2026 seront ici au plus tard le 28 février 2027."),
  ).toBeTruthy();
});
