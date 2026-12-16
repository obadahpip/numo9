// Y-02-T07: Needs-you — the Home preview (top 3, "See all"), the full grouped list, swipe right
// on a bill → confirm sheet that only opens the bill (no approval request is ever sent), swipe
// left → snoozed for one day on this phone per person and organisation (Undo), the empty state
// and the deep links. Swipes are driven through the row's screen-reader actions (the same
// handlers as the gesture); the gesture's thresholds are unit-tested.
import { act, fireEvent, screen, waitFor, within } from "@testing-library/react-native";

import { SNOOZE_MS, useSnoozeStore } from "@/features/home";
import { swipeOutcome, SWIPE_THRESHOLD } from "@/features/home/needsYou/NeedsYouRow";
import { visibleItems, type NeedsYouItem } from "@/features/home/needsYou/needsYouData";
import { useShellPrefs } from "@/shell";
import { useOrgStore } from "@/state";
import { resetMockMMKV } from "@/test/mmkv";
import { http, server } from "@/test/msw";
import { organisation, renderApp, shellEndpoints, signedInSession } from "@/test/shell";

import {
  homeEndpoint,
  NEEDS_YOU_ITEMS,
  needsYouEndpoint,
  ok,
  SECTIONS,
} from "@/test/fixtures/home";

const birch = organisation();

beforeEach(() => {
  resetMockMMKV();
  useOrgStore.getState().clear();
  useShellPrefs.getState().clear();
  useSnoozeStore.getState().clear();
  useOrgStore.getState().setActiveOrg(birch.id, "owner");
});

/** Every write request the screens send (must stay empty: Needs-you never approves). */
function writeSpy(log: string[]) {
  return http.all(/\/api\/v1\/.*/, ({ request }) => {
    if (request.method !== "GET") log.push(`${request.method} ${new URL(request.url).pathname}`);
    return undefined;
  });
}

async function open(initialUrl: string, items = NEEDS_YOU_ITEMS, writes: string[] = []) {
  server.use(
    writeSpy(writes),
    ...shellEndpoints({ organisations: [birch] }),
    homeEndpoint(birch.id, { ...SECTIONS, needs_you: ok({ count: items.length, counts: {} }) }),
    needsYouEndpoint(items),
  );
  const { session } = await signedInSession();
  return renderApp({ session, initialUrl });
}

test("Home preview: the 3 most urgent items and See all → the full list", async () => {
  const app = await open("/home");
  const card = await screen.findByTestId("needs-you-card", {}, { timeout: 5000 });
  await within(card).findByTestId("needs-you-item-t1", {}, { timeout: 5000 });
  expect(within(card).getByText("5 items need you")).toBeTruthy();
  expect(within(card).getByTestId("needs-you-item-b1")).toBeTruthy();
  expect(within(card).getByTestId("needs-you-item-b2")).toBeTruthy();
  expect(within(card).queryByTestId("needs-you-item-c1")).toBeNull();
  await fireEvent.press(within(card).getByRole("button", { name: "See all 5" }));
  await waitFor(() => expect(app.getPathname()).toBe("/needs-you"), { timeout: 5000 });
}, 30_000);

test("full list grouped by kind in priority order; a tap opens the item's link", async () => {
  const app = await open("/needs-you");
  await screen.findByTestId("needs-you-group-tax_due", {}, { timeout: 5000 });
  const groups = screen
    .getAllByTestId(/^needs-you-group-/)
    .map((node) => node.props.testID as string);
  expect(groups).toEqual([
    "needs-you-group-tax_due",
    "needs-you-group-bill_approval",
    "needs-you-group-expense_claim_approval",
    "needs-you-group-capture_review",
  ]);
  expect(screen.getByText("Bills to approve")).toBeTruthy();
  const row = screen.getByTestId("needs-you-item-b1");
  expect(row.props.accessibilityLabel).toContain("Staples Canada");
  expect(row.props.accessibilityLabel).toContain("one thousand two hundred fifty dollars");
  expect(row.props.accessibilityActions.map((a: { label: string }) => a.label)).toEqual([
    "Approve",
    "Snooze 1 day",
  ]);
  await fireEvent.press(screen.getByTestId("needs-you-item-r1"));
  await waitFor(() => expect(app.getPathname()).not.toBe("/needs-you"), { timeout: 5000 });
}, 30_000);

test("swipe right on a bill opens the confirm sheet — it never approves", async () => {
  const writes: string[] = [];
  const app = await open("/needs-you", NEEDS_YOU_ITEMS, writes);
  const row = await screen.findByTestId("needs-you-item-b1", {}, { timeout: 5000 });
  await fireEvent(row, "accessibilityAction", { nativeEvent: { actionName: "swipeRight" } });
  const sheet = await screen.findByTestId("needs-you-confirm");
  expect(within(sheet).getByText("Approve this bill?")).toBeTruthy();
  expect(within(sheet).getByText("Staples Canada")).toBeTruthy();
  expect(within(sheet).getByText("$1,250.00")).toBeTruthy();
  expect(writes).toEqual([]);

  // Cancel: nothing happens.
  await fireEvent.press(within(sheet).getByRole("button", { name: "Cancel" }));
  expect(writes).toEqual([]);
  expect(app.getPathname()).toBe("/needs-you");

  // Confirm: it opens the bill (where the approval is confirmed) — still no write.
  await fireEvent(screen.getByTestId("needs-you-item-b1"), "accessibilityAction", {
    nativeEvent: { actionName: "swipeRight" },
  });
  await fireEvent.press(screen.getByTestId("needs-you-confirm-confirm"));
  await waitFor(() => expect(app.getPathname()).not.toBe("/needs-you"), { timeout: 5000 });
  expect(writes).toEqual([]);
}, 30_000);

test("swipe left snoozes for one day on this phone (Undo brings it back)", async () => {
  await open("/needs-you");
  const row = await screen.findByTestId("needs-you-item-b2", {}, { timeout: 5000 });
  await fireEvent(row, "accessibilityAction", { nativeEvent: { actionName: "snooze" } });
  await waitFor(() => expect(screen.queryByTestId("needs-you-item-b2")).toBeNull());
  expect(screen.getByText("Snoozed until tomorrow: Bell Canada")).toBeTruthy();
  // Stored per person and organisation, for 24 hours.
  const scopes = useSnoozeStore.getState().snoozed;
  const [scope, entries] = Object.entries(scopes)[0] ?? [];
  expect(scope).toMatch(new RegExp(`:${birch.id}$`));
  const until = entries?.["bill_approval:b2"] ?? 0;
  expect(until - Date.now()).toBeGreaterThan(SNOOZE_MS - 60_000);

  await fireEvent.press(screen.getByRole("button", { name: "Undo" }));
  expect(await screen.findByTestId("needs-you-item-b2")).toBeTruthy();
}, 30_000);

test("nothing left: You're all caught up", async () => {
  await open("/needs-you", []);
  const empty = await screen.findByTestId("needs-you-empty", {}, { timeout: 5000 });
  expect(within(empty).getByText("You’re all caught up")).toBeTruthy();
}, 30_000);

test("snoozed items come back after a day; swipe thresholds", () => {
  const items = NEEDS_YOU_ITEMS as unknown as NeedsYouItem[];
  const now = 1_800_000_000_000;
  const snoozed = { "bill_approval:b1": now + SNOOZE_MS };
  expect(visibleItems(items, snoozed, now).map((i) => i.id)).toEqual(["t1", "b2", "c1", "r1"]);
  expect(visibleItems(items, snoozed, now + SNOOZE_MS + 1).map((i) => i.id)).toContain("b1");

  expect(swipeOutcome(SWIPE_THRESHOLD)).toBe("right");
  expect(swipeOutcome(-SWIPE_THRESHOLD)).toBe("left");
  expect(swipeOutcome(SWIPE_THRESHOLD - 1)).toBeNull();
  expect(swipeOutcome(120, 200)).toBeNull(); // a vertical scroll is not a swipe
});

test("the snooze store is per person: another user's snooze doesn't hide the item", async () => {
  await act(async () => {
    useSnoozeStore
      .getState()
      .snooze(`someone-else:${birch.id}`, "bill_approval:b1", Date.now() + SNOOZE_MS);
  });
  await open("/needs-you");
  expect(await screen.findByTestId("needs-you-item-b1", {}, { timeout: 5000 })).toBeTruthy();
}, 30_000);
