import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { configureAnalytics } from "./analytics";
import { analyticsDomain, analyticsEndpoint } from "./analyticsConfig";
import { ctaOf, FUNNEL_EVENTS, GOALS } from "./funnelEvents";
import { WebAnalytics } from "./layout/WebAnalytics";

vi.mock("next/navigation", () => ({ usePathname: () => "/en/pricing" }));

/** Q-01-T26 — funnel analytics events (page → CTA → sign-up step → completed) without cookies. */
async function bodies(beacon: ReturnType<typeof vi.fn>): Promise<Record<string, unknown>[]> {
  const read = (blob: Blob) =>
    new Promise<string>((resolve) => {
      const reader = new FileReader();
      reader.onload = () => resolve(String(reader.result));
      reader.readAsText(blob);
    });
  return Promise.all(
    beacon.mock.calls.map(async (call) => JSON.parse(await read((call as unknown[])[1] as Blob))),
  );
}

describe("funnel events (Q-01-T26)", () => {
  const beacon = vi.fn(() => true);

  beforeEach(() => {
    beacon.mockClear();
    Object.defineProperty(navigator, "sendBeacon", { value: beacon, configurable: true });
    Object.defineProperty(navigator, "doNotTrack", { value: "0", configurable: true });
    configureAnalytics(null);
  });

  it("names CTAs: data-cta elements and CMS block links to a funnel entry only", () => {
    document.body.innerHTML = `
      <a id="a" href="/en/start/trial" data-cta="home_hero_trial"><span id="inner">Start</span></a>
      <section data-block-type="cta"><a id="b" href="/fr/start/accountant">Go</a>
        <a id="c" href="/en/about">About</a></section>
      <a id="d" href="/en/demo">Demo (plain link)</a>
      <button id="e" data-cta="demo_open">Open</button>`;
    const el = (id: string) => document.getElementById(id);
    expect(ctaOf(el("inner"))).toEqual({ cta: "home_hero_trial", target: "/en/start/trial" });
    expect(ctaOf(el("b"))).toEqual({ cta: "cms_cta", target: "/fr/start/accountant" });
    expect(ctaOf(el("c"))).toBeNull();
    expect(ctaOf(el("d"))).toBeNull();
    expect(ctaOf(el("e"))).toEqual({ cta: "demo_open", target: "" });
    expect(ctaOf(null)).toBeNull();
    document.body.innerHTML = "";
  });

  it("page view and CTA click are sent as beacons, no cookie or storage", async () => {
    const user = userEvent.setup();
    render(
      <>
        <WebAnalytics endpoint="https://stats.example/api/event" domain="numo9.example" />
        <a href="#start" data-cta="pricing_trial">
          Start free trial
        </a>
        <a href="#about">About</a>
      </>,
    );
    await user.click(screen.getByText("About"));
    await user.click(screen.getByText("Start free trial"));
    const sent = await bodies(beacon);
    expect(sent.map((b) => b.name)).toEqual(["pageview", "cta_click"]);
    expect(sent[1]).toMatchObject({
      domain: "numo9.example",
      props: { cta: "pricing_trial", target: "/" },
    });
    expect(document.cookie).toBe("");
    expect(window.localStorage.length).toBe(0);
  });

  it("nothing is sent without an endpoint or with Do Not Track", async () => {
    const user = userEvent.setup();
    const { unmount } = render(
      <>
        <WebAnalytics endpoint={null} domain="numo9" />
        <a href="#x" data-cta="x">
          X
        </a>
      </>,
    );
    await user.click(screen.getByText("X"));
    expect(beacon).not.toHaveBeenCalled();
    unmount();
    Object.defineProperty(navigator, "doNotTrack", { value: "1", configurable: true });
    render(<WebAnalytics endpoint="https://stats.example/api/event" domain="numo9" />);
    expect(beacon).not.toHaveBeenCalled();
  });

  it("the event catalogue covers the funnel stages", () => {
    for (const stage of ["pageview", "cta_click", "signup_step", "signup_completed"]) {
      expect(FUNNEL_EVENTS).toContain(stage);
    }
  });

  it("the four goals of Q-04-T09; the browser sends all but subscription_started", () => {
    expect([...GOALS]).toEqual([
      "trial_started",
      "accountant_signup",
      "demo_created",
      "subscription_started",
    ]);
    for (const goal of GOALS.filter((g) => g !== "subscription_started")) {
      expect(FUNNEL_EVENTS).toContain(goal);
    }
  });

  it("endpoint config: https only", () => {
    expect(analyticsEndpoint("https://stats.numo9.ca/api/event")).toBe(
      "https://stats.numo9.ca/api/event",
    );
    expect(analyticsEndpoint("http://stats.numo9.ca/api/event")).toBeNull();
    expect(analyticsEndpoint("")).toBeNull();
    expect(analyticsDomain(" ")).toBe("numo9");
    expect(analyticsDomain("numo9.ca")).toBe("numo9.ca");
  });
});
