import { cleanUrl, configureAnalytics, trackEvent } from "./analytics";

describe("cookie-less analytics (Q-01-T08)", () => {
  const beacon = vi.fn(() => true);

  beforeEach(() => {
    beacon.mockClear();
    Object.defineProperty(navigator, "sendBeacon", { value: beacon, configurable: true });
    Object.defineProperty(navigator, "doNotTrack", { value: "0", configurable: true });
    configureAnalytics(null);
  });

  it("sends nothing until an endpoint is configured", () => {
    expect(trackEvent("pageview")).toBe(false);
    expect(beacon).not.toHaveBeenCalled();
  });

  it("sends a beacon without query string, cookie or identifier", async () => {
    window.history.pushState({}, "", "/en/pricing?email=a@b.ca#top");
    configureAnalytics({ endpoint: "https://stats.example/api/event", domain: "numo9.example" });
    expect(trackEvent("cta_click", { cta: "start_trial" })).toBe(true);
    const [url, blob] = beacon.mock.calls[0] as unknown as [string, Blob];
    expect(url).toBe("https://stats.example/api/event");
    const text = await new Promise<string>((resolve) => {
      const reader = new FileReader();
      reader.onload = () => resolve(String(reader.result));
      reader.readAsText(blob); // jsdom's Blob has no .text()
    });
    const body = JSON.parse(text);
    expect(body).toEqual({
      name: "cta_click",
      url: "http://localhost:3000/en/pricing",
      domain: "numo9.example",
      referrer: null,
      props: { cta: "start_trial" },
    });
    expect(document.cookie).toBe("");
    expect(window.localStorage.length).toBe(0);
  });

  it("respects Do Not Track", () => {
    Object.defineProperty(navigator, "doNotTrack", { value: "1", configurable: true });
    configureAnalytics({ endpoint: "https://stats.example/api/event", domain: "numo9.example" });
    expect(trackEvent("pageview")).toBe(false);
    expect(beacon).not.toHaveBeenCalled();
  });

  it("strips queries and fragments from URLs", () => {
    expect(cleanUrl("https://www.x/en/pricing?token=1#a")).toBe("https://www.x/en/pricing");
    expect(cleanUrl("not a url")).toBe("");
  });
});
