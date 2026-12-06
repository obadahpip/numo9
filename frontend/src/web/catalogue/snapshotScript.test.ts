import { readFileSync } from "node:fs";

import {
  fetchSnapshot,
  SNAPSHOT_FILE,
  validCatalogue,
  validSnapshot,
} from "../../../scripts/web-catalogue-snapshot.mjs";

const body = (language: string) => ({
  version: 1,
  as_of: "2026-12-06",
  locale: language,
  packages: [],
  products: [],
  feature_matrix: { products: [], packages: [], features: [] },
  founding: { total: 1000, allocated: 0, remaining: 1000, complete: false, eligible_packages: [] },
});

describe("build-time snapshot script (Q-01-T07)", () => {
  it("the committed snapshot is valid", () => {
    expect(validSnapshot(JSON.parse(readFileSync(SNAPSHOT_FILE, "utf8")))).toBe(true);
  });

  it("fetches both languages from the API", async () => {
    const fetcher = vi.fn(async (_url: string, init: RequestInit) => {
      const language = (init.headers as Record<string, string>)["Accept-Language"];
      return new Response(JSON.stringify(body(language ?? "")), { status: 200 });
    });
    const snapshot = await fetchSnapshot("http://api/", fetcher as unknown as typeof fetch);
    expect(fetcher).toHaveBeenCalledTimes(2);
    expect(fetcher.mock.calls[0]![0]).toBe("http://api/api/public/v1/catalogue/");
    expect(validSnapshot(snapshot)).toBe(true);
    expect((snapshot.fr as { locale: string }).locale).toBe("fr-CA");
  });

  it("refuses an API error or an answer that isn't a catalogue", async () => {
    const down = vi.fn(async () => new Response("", { status: 502 }));
    await expect(fetchSnapshot("http://api", down as unknown as typeof fetch)).rejects.toThrow(
      /502/,
    );
    expect(validCatalogue({ version: 1 })).toBe(false);
    expect(validCatalogue(null)).toBe(false);
  });
});
