import { fireEvent, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { takeEmail } from "@/web/funnel/trialEmail";
import { renderWithIntl } from "@/test/intl";

import { StartTrial } from "./StartTrial";

/** Z-03 — the hero's trial button grows into the first field of the sign-up. */
const push = vi.fn();
vi.mock("next/navigation", async (original) => ({
  ...(await original<typeof import("next/navigation")>()),
  useRouter: () => ({ push, prefetch: vi.fn() }),
}));

beforeEach(() => push.mockClear());

const show = () => renderWithIntl(<StartTrial trialHref="/en/start/trial" demoHref="/en/demo" />);

it("is a real link, grows on press and hands the email over in memory only", async () => {
  const user = userEvent.setup();
  show();
  const start = screen.getByRole("link", { name: "Start free trial" });
  expect(start).toHaveAttribute("href", "/en/start/trial");
  expect(start).toHaveAttribute("aria-expanded", "false");
  await user.click(start);
  expect(start).toHaveAttribute("aria-expanded", "true");
  expect(push).not.toHaveBeenCalled();
  const email = screen.getByLabelText("Work email");
  await waitFor(() => expect(email).toHaveFocus());
  await user.keyboard(" sam@example.ca {Enter}");
  expect(push).toHaveBeenCalledExactlyOnceWith("/en/start/trial");
  expect(takeEmail()).toBe("sam@example.ca");
  expect(takeEmail()).toBeNull(); // once
});

it("closes with Esc and gives the focus back; an empty field hands over nothing", async () => {
  const user = userEvent.setup();
  show();
  const start = screen.getByRole("link", { name: "Start free trial" });
  await user.click(start);
  await waitFor(() => expect(screen.getByLabelText("Work email")).toHaveFocus());
  await user.keyboard("{Escape}");
  expect(start).toHaveAttribute("aria-expanded", "false");
  expect(start).toHaveFocus();
  await user.click(start);
  await user.click(screen.getByRole("button", { name: "Continue" }));
  expect(push).toHaveBeenCalledTimes(1);
  expect(takeEmail()).toBeNull();
});

it("leaves a click meant for a new tab to the browser", () => {
  show();
  const start = screen.getByRole("link", { name: "Start free trial" });
  const stay = vi.fn((event: Event) => event.preventDefault()); // jsdom can't navigate
  window.addEventListener("click", stay, { once: true });
  fireEvent.click(start, { ctrlKey: true });
  expect(start).toHaveAttribute("aria-expanded", "false");
  expect(push).not.toHaveBeenCalled();
});
