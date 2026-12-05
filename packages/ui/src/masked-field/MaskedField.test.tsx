import { act, createEvent, fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { expectNoAxeViolations } from "../test/axe";
import { MaskedField } from "./MaskedField";
import { TEST_SIN, sinLabels } from "./fixtures";

/**
 * M-01-T13 — MaskedField states: masked (announced as masked with the last digits, copy blocked),
 * revealing, revealed with a countdown that re-masks after 60 s (copy allowed), Hide, a failed
 * reveal stays masked, no permission, empty with Add, error.
 */
afterEach(() => vi.useRealTimers());

it("is masked by default: screen readers hear 'masked', copying is blocked", async () => {
  render(<MaskedField masked="*** *** 286" labels={sinLabels} onReveal={async () => TEST_SIN} />);
  const value = screen.getByText("*** *** 286");
  expect(value).toHaveAccessibleDescription("SIN, masked, ends in 286");
  const copy = createEvent.copy(value);
  fireEvent(value, copy);
  expect(copy.defaultPrevented).toBe(true);
  expect(screen.getByRole("button", { name: "Reveal — SIN" })).toBeInTheDocument();
  await expectNoAxeViolations();
});

it("reveals, counts down and re-masks after 60 seconds; copy allowed while shown", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  const onReveal = vi.fn(async () => TEST_SIN);
  const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
  render(<MaskedField masked="*** *** 286" labels={sinLabels} onReveal={onReveal} />);
  await user.click(screen.getByRole("button", { name: "Reveal — SIN" }));
  const value = await screen.findByText(TEST_SIN);
  expect(screen.getByRole("status")).toHaveTextContent("SIN shown for 60 seconds");
  expect(screen.getByRole("button", { name: "Hide · 1:00" })).toBeInTheDocument();
  const copy = createEvent.copy(value);
  fireEvent(value, copy);
  expect(copy.defaultPrevented).toBe(false);
  act(() => vi.advanceTimersByTime(13_000));
  expect(screen.getByRole("button", { name: "Hide · 0:47" })).toBeInTheDocument();
  act(() => vi.advanceTimersByTime(47_000));
  expect(await screen.findByText("*** *** 286")).toBeInTheDocument();
  expect(screen.queryByText(TEST_SIN)).not.toBeInTheDocument();
  expect(screen.getByRole("status")).toHaveTextContent("SIN masked again");
  expect(onReveal).toHaveBeenCalledTimes(1);
});

it("hides on demand and stays masked when the reveal is refused", async () => {
  const { rerender } = render(
    <MaskedField masked="*** *** 286" labels={sinLabels} onReveal={async () => TEST_SIN} />,
  );
  await userEvent.click(screen.getByRole("button", { name: "Reveal — SIN" }));
  await userEvent.click(await screen.findByRole("button", { name: /Hide/ }));
  expect(screen.getByText("*** *** 286")).toBeInTheDocument();
  rerender(<MaskedField masked="*** *** 286" labels={sinLabels} onReveal={async () => null} />);
  await userEvent.click(screen.getByRole("button", { name: "Reveal — SIN" }));
  expect(screen.getByText("*** *** 286")).toBeInTheDocument();
});

it("has no Reveal without permission; empty and error states", async () => {
  const onAdd = vi.fn();
  const { rerender } = render(
    <MaskedField masked="*** *** 286" labels={sinLabels} canReveal={false} />,
  );
  expect(screen.queryByRole("button")).not.toBeInTheDocument();
  rerender(<MaskedField masked="" labels={sinLabels} onAdd={onAdd} />);
  expect(screen.getByText("No SIN on file")).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Add" }));
  expect(onAdd).toHaveBeenCalled();
  rerender(<MaskedField masked="*** *** 286" labels={sinLabels} error="This SIN doesn't pass." />);
  expect(screen.getByText("*** *** 286")).toHaveAccessibleDescription(
    "SIN, masked, ends in 286 This SIN doesn't pass.",
  );
});
