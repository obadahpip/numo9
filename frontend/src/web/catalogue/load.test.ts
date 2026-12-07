import { isCatalogue, loadCatalogue, publicApiBase, snapshotCatalogue } from "./load";
import { longDate } from "./PricesAsOf";
import type { Catalogue } from "./types";

function catalogue(overrides: Partial<Catalogue> = {}): Catalogue {
  return {
    version: 1,
    currency: "CAD",
    tax_behaviour: "exclusive",
    as_of: "2026-12-06",
    generated_at: "2026-12-06T12:00:00Z",
    locale: "en-ca",
    packages: [],
    products: [],
    feature_matrix: { products: [], packages: [], features: [] },
    founding: {
      total: 1000,
      allocated: 0,
      remaining: 1000,
      complete: false,
      eligible_packages: [],
    },
    ...overrides,
  };
}

const SNAPSHOT = {
  snapshot_version: 1,
  generated_at: "2026-11-30T00:00:00Z",
  en: catalogue({ as_of: "2026-11-30" }),
  fr: catalogue({ as_of: "2026-11-30", locale: "fr-ca" }),
};

const ok = (body: unknown) =>
  vi.fn(async () => new Response(JSON.stringify(body), { status: 200 })) as unknown as typeof fetch;

describe("public catalogue loader (Q-01-T07)", () => {
  it("reads the backend URL from NUMO9_PUBLIC_API_URL, else NUMO9_BACKEND_URL", () => {
    expect(publicApiBase({ NUMO9_PUBLIC_API_URL: "https://api.example/ " })).toBe(
      "https://api.example",
    );
    expect(publicApiBase({ NUMO9_BACKEND_URL: "http://backend:8000/" })).toBe(
      "http://backend:8000",
    );
    expect(publicApiBase({})).toBeNull();
    expect(publicApiBase({ NUMO9_PUBLIC_API_URL: "ftp://x" })).toBeNull();
    expect(publicApiBase({ NUMO9_PUBLIC_API_URL: "not a url" })).toBeNull();
  });

  it("uses the live catalogue, in the page language, revalidated every 60 s", async () => {
    const fetcher = ok(catalogue({ as_of: "2026-12-06" }));
    const result = await loadCatalogue("fr", {
      fetcher,
      env: { NUMO9_PUBLIC_API_URL: "http://api" },
      snapshot: SNAPSHOT,
    });
    expect(result.source).toBe("live");
    expect(result.catalogue.as_of).toBe("2026-12-06");
    const [url, init] = (fetcher as unknown as ReturnType<typeof vi.fn>).mock.calls[0]!;
    expect(url).toBe("http://api/api/public/v1/catalogue/");
    expect(init.headers["Accept-Language"]).toBe("fr-CA");
    expect(init.next).toEqual({ revalidate: 60, tags: ["catalogue"] });
  });

  it.each([
    ["no API configured", {}, ok(catalogue())],
    [
      "network error",
      { NUMO9_PUBLIC_API_URL: "http://api" },
      vi.fn(async () => {
        throw new TypeError("fetch failed");
      }) as unknown as typeof fetch,
    ],
    [
      "server error",
      { NUMO9_PUBLIC_API_URL: "http://api" },
      vi.fn(async () => new Response("down", { status: 503 })) as unknown as typeof fetch,
    ],
    ["not a catalogue", { NUMO9_PUBLIC_API_URL: "http://api" }, ok({ hello: "world" })],
    ["another version", { NUMO9_PUBLIC_API_URL: "http://api" }, ok(catalogue({ version: 2 }))],
  ])("falls back to the dated snapshot: %s", async (_label, env, fetcher) => {
    const result = await loadCatalogue("en", { fetcher, env, snapshot: SNAPSHOT });
    expect(result).toEqual({ catalogue: SNAPSHOT.en, source: "snapshot" });
  });

  it("the committed snapshot is a valid catalogue in both languages", () => {
    expect(isCatalogue(snapshotCatalogue("en"))).toBe(true);
    expect(isCatalogue(snapshotCatalogue("fr"))).toBe(true);
    expect(snapshotCatalogue("fr").locale).toBe("fr-ca");
  });

  it("formats the snapshot date in long form per locale", () => {
    expect(longDate("2026-12-06", "en-CA")).toBe("December 6, 2026");
    expect(longDate("2026-12-06", "fr-CA")).toBe("6 décembre 2026");
  });
});
