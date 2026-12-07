import { fireEvent, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import { chapterAt, clock, type SessionDetail } from "./api";
import { TrainingPlayer } from "./TrainingPlayer";

/** T-03-T15 — the player: configurable video URL with chapters and transcript; empty state. */
const base: SessionDetail = {
  id: "S04",
  title: "Core books",
  audience: "Accountant, org user (core)",
  minutes: 50,
  script: "training/scripts/s04-core-books/",
  chapters: [
    { title: "Chart of accounts", start: 0 },
    { title: "Sales and the invoice revision 101 → 101-1", start: 840 },
  ],
  recording: null,
  watched: false,
};

afterEach(() => vi.unstubAllGlobals());

function serve(detail: SessionDetail, transcript = "Welcome to core books.") {
  const fetcher = vi.fn(
    serveJson((url, init) => {
      if (url.endsWith("/watched")) return { body: { watched: (init?.method ?? "GET") === "PUT" } };
      return { body: detail };
    }),
  );
  vi.stubGlobal("fetch", (url: string, init?: RequestInit) =>
    url.endsWith(".txt") ? Promise.resolve(new Response(transcript)) : fetcher(url, init),
  );
  return fetcher;
}

it("shows the empty state with chapters and the script when no recording is published", async () => {
  serve(base);
  const { container } = renderWithIntl(<TrainingPlayer session="S04" />);
  expect(
    await screen.findByRole("heading", { name: "The recording isn't published yet" }),
  ).toBeInTheDocument();
  expect(screen.queryByTestId("training-video")).not.toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Read the script" })).toHaveAttribute(
    "href",
    "/docs/training/scripts/s04-core-books/",
  );
  expect(
    screen.getByRole("button", {
      name: "Play from 14:00: Sales and the invoice revision 101 → 101-1",
    }),
  ).toBeDisabled();
  expect(screen.getByText("The transcript is published with the recording.")).toBeInTheDocument();
  await expectNoAxeViolations(container);
});

it("plays the configured video with captions, seeks chapters, shows the transcript, ticks watched", async () => {
  const fetcher = serve({
    ...base,
    recording: {
      video: "https://videos.example.test/s04.mp4",
      captions: "https://videos.example.test/s04.vtt",
      transcript: "https://videos.example.test/s04.txt",
    },
  });
  renderWithIntl(<TrainingPlayer session="S04" start={840} />);
  const video = (await screen.findByTestId("training-video")) as HTMLVideoElement;
  expect(video.querySelector("source")).toHaveAttribute(
    "src",
    "https://videos.example.test/s04.mp4",
  );
  expect(video.querySelector("track")).toHaveAttribute(
    "src",
    "https://videos.example.test/s04.vtt",
  );
  const chapter = screen.getByRole("button", { name: /Play from 14:00/ });
  expect(chapter).toHaveAttribute("aria-current", "step"); // started at ?t=840
  video.play = vi.fn(() => Promise.resolve());
  await userEvent.click(screen.getByRole("button", { name: /Play from 0:00/ }));
  expect(video.currentTime).toBe(0);
  expect(screen.getByRole("button", { name: /Play from 0:00/ })).toHaveAttribute(
    "aria-current",
    "step",
  );
  Object.defineProperty(video, "currentTime", { value: 900, configurable: true });
  fireEvent.timeUpdate(video);
  expect(chapter).toHaveAttribute("aria-current", "step");
  expect(await screen.findByText("Welcome to core books.")).toBeInTheDocument();
  await userEvent.click(screen.getByRole("checkbox", { name: "I've watched this session" }));
  await waitFor(() => expect(screen.getByText("Marked as watched.")).toBeInTheDocument());
  expect(fetcher).toHaveBeenCalledWith(
    "/api/v1/training/sessions/S04/watched",
    expect.objectContaining({ method: "PUT" }),
  );
});

it("says when the session doesn't exist", async () => {
  vi.stubGlobal("fetch", vi.fn(serveJson(() => ({ status: 404, body: {} }))));
  renderWithIntl(<TrainingPlayer session="S99" />);
  expect(
    await screen.findByRole("heading", { name: "There's no training session with this name." }),
  ).toBeInTheDocument();
});

it("formats clocks and finds the current chapter", () => {
  expect(clock(0)).toBe("0:00");
  expect(clock(840)).toBe("14:00");
  expect(clock(3725)).toBe("1:02:05");
  expect(chapterAt(base.chapters, 839)).toBe(0);
  expect(chapterAt(base.chapters, 840)).toBe(1);
});
