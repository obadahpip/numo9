/** Runtime fallback (X-01-T19): a missing French key renders English, never the raw key. */
import { render, screen } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import { vi } from "vitest";

import { defineMessages, useFormatMessage } from "./index";
import {
  formatEnglish,
  MAX_REPORTS,
  MISSING_KEY_URL,
  reportMissingKey,
  resetReported,
} from "./fallback";

const m = defineMessages({
  title: { id: "demo.title", defaultMessage: "Invoices", description: "d" },
  overdue: {
    id: "demo.overdue",
    defaultMessage: "{count, plural, one {# invoice overdue} other {# invoices overdue}}",
    description: "d",
  },
  empty: { id: "demo.empty", defaultMessage: "Nothing yet", description: "d" },
});

function Screen() {
  const fm = useFormatMessage();
  return (
    <>
      <h1>{fm(m.title)}</h1>
      <p>{fm(m.overdue, { count: 3 })}</p>
      <p>{fm(m.empty)}</p>
    </>
  );
}

const beacon = vi.fn<(url: string, body?: BodyInit | null) => boolean>(() => true);

beforeEach(() => {
  resetReported();
  beacon.mockClear();
  Object.defineProperty(navigator, "sendBeacon", { value: beacon, configurable: true });
});

function renderFrench(messages: Record<string, unknown>) {
  return render(
    <NextIntlClientProvider locale="fr-CA" messages={messages} timeZone="America/Toronto">
      <Screen />
    </NextIntlClientProvider>,
  );
}

describe("missing French key", () => {
  it("shows the English text, never the raw key, and reports each key once", async () => {
    const { rerender } = renderFrench({ demo: { title: "Factures", empty: "" } });
    expect(screen.getByRole("heading")).toHaveTextContent("Factures");
    expect(screen.getByText("3 invoices overdue")).toBeInTheDocument(); // missing → English ICU
    expect(screen.getByText("Nothing yet")).toBeInTheDocument(); // empty → English
    expect(document.body.textContent).not.toContain("demo.");
    const keys = await Promise.all(
      beacon.mock.calls.map(async ([url, body]) => {
        expect(url).toBe(MISSING_KEY_URL);
        const text = await new Promise<string>((resolve) => {
          const reader = new FileReader();
          reader.onload = () => resolve(String(reader.result));
          reader.readAsText(body as Blob);
        });
        return JSON.parse(text) as Record<string, string>;
      }),
    );
    expect(keys).toEqual([
      { key: "demo.overdue", route: "/", locale: "fr-CA" },
      { key: "demo.empty", route: "/", locale: "fr-CA" },
    ]);
    // Re-rendering the same screen sends nothing more.
    rerender(
      <NextIntlClientProvider
        locale="fr-CA"
        messages={{ demo: { title: "Factures", empty: "" } }}
        timeZone="America/Toronto"
      >
        <Screen />
      </NextIntlClientProvider>,
    );
    expect(beacon).toHaveBeenCalledTimes(2);
  });

  it("a complete catalogue reports nothing", () => {
    renderFrench({
      demo: {
        title: "Factures",
        overdue: "{count, plural, one {# facture en retard} other {# factures en retard}}",
        empty: "Rien pour l’instant",
      },
    });
    expect(screen.getByText("3 factures en retard")).toBeInTheDocument();
    expect(beacon).not.toHaveBeenCalled();
  });

  it("caps the reports of one page session", () => {
    for (let n = 0; n < MAX_REPORTS + 5; n += 1) reportMissingKey(`demo.key${n}`, "fr-CA");
    expect(beacon).toHaveBeenCalledTimes(MAX_REPORTS);
  });

  it("formats the English source with ICU values", () => {
    expect(formatEnglish(m.overdue, { count: 1 })).toBe("1 invoice overdue");
  });
});
