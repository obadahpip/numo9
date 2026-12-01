import { act, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import type { TimerState } from "./api";
import { MONDAY, ORG, RENO, options, timeEntry, timerState } from "./fixtures";
import { TIMER_EVENT, TimerChip } from "./TimerChip";

/**
 * J-02-T09 — the timer chip: the running timer comes from the server, so a reload (a new mount)
 * keeps it ticking; start, stop, and the overnight prompt (split / adjust / keep).
 */
interface Sent {
  url: string;
  method: string;
  body: Record<string, unknown> | null;
}

function serve(initial: TimerState | null) {
  const server = { timer: initial };
  const sent: Sent[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        const call = {
          url,
          method: init?.method ?? "GET",
          body: init?.body ? (JSON.parse(String(init.body)) as Record<string, unknown>) : null,
        };
        sent.push(call);
        if (url.includes("/time-entries/options")) return { body: options };
        if (url.endsWith("/timer/start")) {
          server.timer = timerState({ elapsed_seconds: 0 });
          return { status: 201, body: { timer: server.timer, stopped: [] } };
        }
        if (url.endsWith("/timer/stop")) {
          server.timer = null;
          const minutes = (call.body?.minutes as number | undefined) ?? 85;
          return { body: { entries: [timeEntry({ minutes })] } };
        }
        if (url.endsWith("/timer") && call.method === "DELETE") {
          server.timer = null;
          return { status: 204, body: null };
        }
        return { body: { timer: server.timer } };
      }),
    ),
  );
  return sent;
}

describe("TimerChip (J-02-T09)", () => {
  it("a reload keeps the running timer: it is read from the server", async () => {
    serve(timerState({ elapsed_seconds: 5050 }));
    const first = renderWithIntl(<TimerChip org={ORG} />);
    expect(
      await screen.findByRole("timer", { name: "Timer on RENO-24: 1:24:10" }),
    ).toBeInTheDocument();
    await expectNoAxeViolations(first.container);
    first.unmount(); // the page reloads…
    renderWithIntl(<TimerChip org={ORG} />);
    expect(
      await screen.findByRole("timer", { name: /Timer on RENO-24: 1:24:1\d/ }),
    ).toBeInTheDocument();
  });

  it("ticks every second", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    serve(timerState({ elapsed_seconds: 59 }));
    renderWithIntl(<TimerChip org={ORG} />);
    expect(await screen.findByRole("timer", { name: /0:00:59/ })).toBeInTheDocument();
    await act(async () => {
      vi.advanceTimersByTime(2000);
    });
    expect(screen.getByRole("timer", { name: /0:01:0\d/ })).toBeInTheDocument();
    vi.useRealTimers();
  });

  it("starts a timer and stops it", async () => {
    const sent = serve(null);
    const heard = vi.fn();
    window.addEventListener(TIMER_EVENT, heard);
    renderWithIntl(<TimerChip org={ORG} />);
    await userEvent.click(await screen.findByRole("button", { name: "Start timer" }));
    const dialog = await screen.findByRole("dialog", { name: "Start a timer" });
    await waitFor(() => expect(screen.getAllByRole("option").length).toBeGreaterThan(1));
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "Project" }), RENO.id);
    await userEvent.type(screen.getByRole("textbox", { name: "Notes" }), "Tear-out");
    await userEvent.click(screen.getByRole("button", { name: "Start" }));
    expect(await screen.findByRole("timer", { name: /Timer on RENO-24/ })).toBeInTheDocument();
    expect(dialog).not.toBeInTheDocument();
    const start = sent.find((s) => s.url.endsWith("/timer/start"))!;
    expect(start.body).toMatchObject({
      project: RENO.id,
      task: null,
      billable: true,
      notes: "Tear-out",
    });
    expect(typeof start.body?.time_zone).toBe("string");
    await userEvent.click(screen.getByRole("button", { name: "Stop" }));
    expect(await screen.findByRole("button", { name: "Start timer" })).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent("1:25 h kept on RENO-24.");
    expect(heard).toHaveBeenCalledTimes(2);
    window.removeEventListener(TIMER_EVENT, heard);
  });

  it("asks before stopping a timer that ran overnight: split, adjust or keep", async () => {
    const overnight = timerState({
      elapsed_seconds: 40800,
      overnight: true,
      days: [
        { date: MONDAY, minutes: 355 },
        { date: "2026-11-24", minutes: 325 },
      ],
    });
    const sent = serve(overnight);
    renderWithIntl(<TimerChip org={ORG} />);
    await userEvent.click(await screen.findByRole("button", { name: "Stop" }));
    const dialog = await screen.findByRole("dialog", { name: "This timer has run 11:20 h" });
    expect(dialog).toHaveTextContent("Split at midnight (11-23 5:55, 11-24 5:25)");
    await userEvent.click(screen.getByRole("radio", { name: "Adjust the time" }));
    await userEvent.type(screen.getByRole("textbox", { name: "Time to keep" }), "2.5");
    await userEvent.click(screen.getByRole("button", { name: "Stop timer" }));
    await waitFor(() => expect(sent.some((s) => s.url.endsWith("/timer/stop"))).toBe(true));
    expect(sent.find((s) => s.url.endsWith("/timer/stop"))!.body).toEqual({ minutes: 150 });
  });

  it("splits at midnight by default", async () => {
    const sent = serve(timerState({ elapsed_seconds: 40800, overnight: true }));
    renderWithIntl(<TimerChip org={ORG} />);
    await userEvent.click(await screen.findByRole("button", { name: "Stop" }));
    await userEvent.click(await screen.findByRole("button", { name: "Stop timer" }));
    await waitFor(() => expect(sent.some((s) => s.url.endsWith("/timer/stop"))).toBe(true));
    expect(sent.find((s) => s.url.endsWith("/timer/stop"))!.body).toEqual({ split: true });
  });

  it("shows nothing without the permission", async () => {
    vi.stubGlobal("fetch", vi.fn(serveJson(() => ({ status: 403, body: { detail: "No" } }))));
    const { container } = renderWithIntl(<TimerChip org={ORG} />);
    await waitFor(() => expect(fetch).toHaveBeenCalled());
    expect(container).toBeEmptyDOMElement();
  });
});
