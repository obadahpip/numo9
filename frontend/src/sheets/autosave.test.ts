import { vi } from "vitest";

import type { ApiResult } from "@/auth/client";

import type { PatchAnswer, PatchChange, Refusal } from "./api";
import { Autosave, type SaveState } from "./autosave";

type Send = (base: number, changes: PatchChange[]) => Promise<ApiResult<PatchAnswer & Refusal>>;

function answer(
  version: number,
  extra: Partial<PatchAnswer> = {},
): ApiResult<PatchAnswer & Refusal> {
  return {
    status: 200,
    body: { version, applied: [], conflicts: [], remote: {}, values: {}, ...extra },
  };
}

function setup(send: Send) {
  vi.useFakeTimers();
  const states: SaveState[] = [];
  const answers: PatchAnswer[] = [];
  const saver = new Autosave({
    version: 3,
    send,
    onState: (s) => states.push(s),
    onAnswer: (a) => answers.push(a),
    delay: 800,
  });
  return { saver, states, answers, last: () => states[states.length - 1]! };
}

afterEach(() => vi.useRealTimers());

/** L-01-T09 — debounced patches on an optimistic version; conflicts; offline retries. */
describe("Autosave (L-01-T09)", () => {
  it("debounces edits into one patch on the version last seen", async () => {
    const send = vi.fn<Send>(async () => answer(4, { applied: ["A1", "B1"] }));
    const { saver, last } = setup(send);
    saver.queue("A1", 1);
    vi.advanceTimersByTime(500);
    saver.queue("B1", "Rent");
    saver.queue("A1", 2); // the newer value replaces the older one
    expect(last().status).toBe("pending");
    vi.advanceTimersByTime(799);
    expect(send).not.toHaveBeenCalled();
    await vi.advanceTimersByTimeAsync(1);
    expect(send).toHaveBeenCalledWith(3, [
      { cell: "A1", set: 2 },
      { cell: "B1", set: "Rent" },
    ]);
    expect(saver.version).toBe(4);
    expect(last()).toMatchObject({ status: "saved", unsaved: 0, conflicts: 0 });
  });

  it("merges what others saved and reports conflicts; Keep mine re-sends with force", async () => {
    const send = vi
      .fn<Send>()
      .mockResolvedValueOnce(
        answer(6, {
          applied: ["C3"],
          remote: { A1: 100 },
          conflicts: [{ cell: "B3", theirs: 37500, by: "Ana Nguyen", at: "2026-12-03T14:02:00Z" }],
        }),
      )
      .mockResolvedValueOnce(answer(7, { applied: ["B3"] }));
    const { saver, answers, last } = setup(send);
    saver.queue("B3", 37700);
    saver.queue("C3", "Agrees to TB");
    await vi.advanceTimersByTimeAsync(800);
    expect(answers[0]!.remote).toEqual({ A1: 100 });
    expect(last()).toMatchObject({ status: "conflict", conflicts: 1 });
    expect(saver.hasConflicts).toBe(true);
    saver.queue("B3", 37700, true);
    await vi.advanceTimersByTimeAsync(800);
    expect(send.mock.calls[1]).toEqual([6, [{ cell: "B3", set: 37700, force: true }]]);
    expect(last()).toMatchObject({ status: "saved", conflicts: 0 });
  });

  it("Use theirs drops the change", async () => {
    const send = vi.fn<Send>(async () =>
      answer(5, { conflicts: [{ cell: "B3", theirs: 1, by: "Ana", at: "" }] }),
    );
    const { saver, last } = setup(send);
    saver.queue("B3", 2);
    await vi.advanceTimersByTimeAsync(800);
    saver.dropConflict("B3");
    expect(last()).toMatchObject({ status: "saved", conflicts: 0, unsaved: 0 });
  });

  it("keeps changes while offline and retries with a growing pause", async () => {
    const send = vi
      .fn<Send>()
      .mockResolvedValueOnce({ status: 0, body: {} as PatchAnswer & Refusal })
      .mockResolvedValueOnce({ status: 503, body: {} as PatchAnswer & Refusal })
      .mockResolvedValueOnce(answer(4, { applied: ["A1"] }));
    const { saver, last } = setup(send);
    saver.queue("A1", 1);
    await vi.advanceTimersByTimeAsync(800);
    expect(last()).toMatchObject({ status: "offline", unsaved: 1 });
    await vi.advanceTimersByTimeAsync(1999);
    expect(send).toHaveBeenCalledTimes(1);
    await vi.advanceTimersByTimeAsync(1);
    expect(send).toHaveBeenCalledTimes(2);
    await vi.advanceTimersByTimeAsync(4000);
    expect(send).toHaveBeenCalledTimes(3);
    expect(last()).toMatchObject({ status: "saved", unsaved: 0 });
  });

  it("one patch in flight; an edit made meanwhile goes in the next one", async () => {
    let release: (value: ApiResult<PatchAnswer & Refusal>) => void = () => undefined;
    const send = vi
      .fn<Send>()
      .mockImplementationOnce(() => new Promise((resolve) => (release = resolve)))
      .mockResolvedValueOnce(answer(5, { applied: ["A1"] }));
    const { saver } = setup(send);
    saver.queue("A1", 1);
    await vi.advanceTimersByTimeAsync(800);
    saver.queue("A1", 9);
    await vi.advanceTimersByTimeAsync(800);
    expect(send).toHaveBeenCalledTimes(1);
    release(answer(4, { applied: ["A1"] }));
    await vi.advanceTimersByTimeAsync(800);
    expect(send).toHaveBeenCalledTimes(2);
    expect(send.mock.calls[1]).toEqual([4, [{ cell: "A1", set: 9 }]]);
  });

  it("a refusal keeps the changes and says why", async () => {
    const send = vi.fn<Send>(async () => ({
      status: 409,
      body: { detail: "This sheet is read-only." } as PatchAnswer & Refusal,
    }));
    const { saver, last } = setup(send);
    saver.queue("A1", 1);
    await vi.advanceTimersByTimeAsync(800);
    expect(last()).toMatchObject({
      status: "error",
      unsaved: 1,
      message: "This sheet is read-only.",
    });
  });
});
