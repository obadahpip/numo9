// Y-01-T21: the organisation switcher — roles and labels, search over 7, switching clears the
// previous organisation's data and loads the new one (keys carry the organisation id), the last
// organisation is kept, 0 organisations → "not set up yet".
import { act, fireEvent, screen, waitFor, within } from "@testing-library/react-native";

import { orgLabels } from "@/features/shell/OrgSwitcherSheet";
import { orgIdOfKey } from "@/query";
import { useShellPrefs } from "@/shell";
import { STATE_STORAGE_ID } from "@/storage";
import { useOrgStore } from "@/state";
import { mmkvEntries, resetMockMMKV } from "@/test/mmkv";
import { server } from "@/test/msw";
import {
  ORG_IDS,
  organisation,
  renderApp,
  shellEndpoints,
  signedInSession,
  type RenderedApp,
} from "@/test/shell";

const birch = organisation();
const alder = organisation({
  id: ORG_IDS.alder,
  name: "Alder Bakery",
  status: "trial",
  membership: { role: "purchasing" },
  founding: true,
});
const cedar = organisation({
  id: ORG_IDS.cedar,
  name: "Cédar Café",
  status: "demo",
  membership: null,
  via_practices: [
    {
      practice_id: "0b8f1c3e-9999-4999-8999-000000000009",
      practice_name: "Profitex",
      practice_role: "accountant",
      assignment_role: "full_service",
      assigned_staff: true,
    },
  ],
});

beforeEach(() => {
  resetMockMMKV();
  useOrgStore.getState().clear();
  useShellPrefs.getState().clear();
});

async function openSwitcher(app: RenderedApp) {
  await waitFor(() => expect(app.getPathname()).toBe("/home"));
  await fireEvent.press(screen.getByTestId("org-switcher-button"));
  return screen.findByTestId("org-switcher");
}

test("orgLabels: demo, trial, read-only, founding", () => {
  expect(orgLabels({ status: "active", founding: false })).toEqual([]);
  expect(orgLabels({ status: "trial", founding: true })).toEqual(["trial", "founding"]);
  expect(orgLabels({ status: "demo", founding: false })).toEqual(["demo"]);
  expect(orgLabels({ status: "read_only", founding: false })).toEqual(["readOnly"]);
});

test("rows show the role, the labels and the current organisation", async () => {
  useOrgStore.getState().setActiveOrg(birch.id, "owner");
  server.use(...shellEndpoints({ organisations: [alder, birch, cedar] }));
  const { session } = await signedInSession();
  const app = await renderApp({ session });
  const sheet = await openSwitcher(app);

  const birchRow = within(sheet).getByTestId(`org-row-${birch.id}`);
  expect(birchRow.props.accessibilityLabel).toBe("Birch Garage, Owner, Current organisation");
  expect(within(sheet).getByTestId(`org-row-${alder.id}`).props.accessibilityLabel).toBe(
    "Alder Bakery, Purchasing, Trial, Founding",
  );
  expect(within(sheet).getByTestId(`org-row-${cedar.id}`).props.accessibilityLabel).toBe(
    "Cédar Café, Through Profitex, Demo",
  );
  expect(within(sheet).getByTestId(`org-label-${alder.id}-founding`)).toBeTruthy();
  // 3 organisations: no search field.
  expect(within(sheet).queryByTestId("org-search")).toBeNull();
});

test("more than 7 organisations: search, accent and case tolerant", async () => {
  const many = Array.from({ length: 8 }, (_, i) =>
    organisation({
      id: `0b8f1c3e-4444-4444-8444-00000000001${i}`,
      name: i === 5 ? "Érable Plomberie" : `Client ${i + 1}`,
    }),
  );
  useOrgStore.getState().setActiveOrg(many[0]?.id ?? "", "owner");
  server.use(...shellEndpoints({ organisations: many }));
  const { session } = await signedInSession();
  const app = await renderApp({ session });
  const sheet = await openSwitcher(app);

  const search = within(sheet).getByTestId("org-search");
  await fireEvent.changeText(search, "erable");
  await waitFor(() => expect(within(sheet).getAllByText(/Plomberie|Client/)).toHaveLength(1));
  expect(within(sheet).getByText("Érable Plomberie")).toBeTruthy();
  await fireEvent.changeText(search, "zzzz");
  expect(await within(sheet).findByTestId("org-search-empty")).toBeTruthy();
});

test("switching organisation clears the visible data, loads the new one, keys carry the org id", async () => {
  useOrgStore.getState().setActiveOrg(birch.id, "owner");
  server.use(
    ...shellEndpoints({
      organisations: [alder, birch],
      unread: { [birch.id]: 3, [alder.id]: 0 },
    }),
  );
  const { session } = await signedInSession();
  const app = await renderApp({ session });
  await waitFor(() => expect(app.getPathname()).toBe("/home"));
  expect(await screen.findByLabelText("Notifications, 3 unread")).toBeTruthy();

  const sheet = await openSwitcher(app);
  await fireEvent.press(within(sheet).getByTestId(`org-row-${alder.id}`));

  await waitFor(() =>
    expect(screen.getByTestId("org-switcher-button").props.accessibilityLabel).toBe(
      "Organisation: Alder Bakery",
    ),
  );
  await waitFor(() => expect(app.getPathname()).toBe("/home"));
  // Birch's count is not shown for Alder; Alder's own count is loaded.
  expect(screen.queryByLabelText("Notifications, 3 unread")).toBeNull();
  expect(await screen.findByLabelText("Notifications")).toBeTruthy();
  expect(useOrgStore.getState()).toMatchObject({ activeOrgId: alder.id, role: "purchasing" });

  const orgsInCache = new Set(
    app.queryClient
      .getQueryCache()
      .getAll()
      .map((q) => orgIdOfKey(q.queryKey))
      .filter(Boolean),
  );
  expect(orgsInCache).toEqual(new Set([birch.id, alder.id]));
  // The two organisations' counts live under different keys.
  const unread = app.queryClient
    .getQueryCache()
    .findAll({ predicate: (q) => q.queryKey.includes("unread-count") })
    .map((q) => [orgIdOfKey(q.queryKey), q.state.data]);
  expect(unread).toEqual(
    expect.arrayContaining([
      [birch.id, 3],
      [alder.id, 0],
    ]),
  );
  // Persisted: the app reopens in Alder.
  expect(String(mmkvEntries(STATE_STORAGE_ID).get("org"))).toContain(alder.id);
});

test("several organisations and none chosen: the chooser, then the chosen one is kept", async () => {
  server.use(...shellEndpoints({ organisations: [alder, birch] }));
  const { session } = await signedInSession();
  const app = await renderApp({ session });

  const chooser = await screen.findByTestId("org-chooser");
  await fireEvent.press(within(chooser).getByTestId(`org-row-${birch.id}`));
  await waitFor(() => expect(app.getPathname()).toBe("/home"));
  expect(useOrgStore.getState().activeOrgId).toBe(birch.id);

  // Kept on the phone for the next start (the org store's persisted state in MMKV).
  const saved = JSON.parse(String(mmkvEntries(STATE_STORAGE_ID).get("org"))) as {
    state: { activeOrgId: string; role: string };
  };
  expect(saved.state).toEqual({ activeOrgId: birch.id, role: "owner" });
});

test("an organisation removed from the list is forgotten and the person chooses again", async () => {
  useOrgStore.getState().setActiveOrg(ORG_IDS.cedar, "owner"); // no longer accessible
  server.use(...shellEndpoints({ organisations: [alder, birch] }));
  const { session } = await signedInSession();
  await renderApp({ session });
  expect(await screen.findByTestId("org-chooser")).toBeTruthy();
  expect(useOrgStore.getState().activeOrgId).toBeNull();
});

test("0 organisations: a friendly 'not set up yet' with Check again and Sign out", async () => {
  let list: (typeof birch)[] = [];
  server.use(...shellEndpoints({ organisations: () => list }));
  const { session } = await signedInSession("new.hire@birch.ca");
  const app = await renderApp({ session });

  expect(await screen.findByTestId("no-organisations")).toBeTruthy();
  expect(screen.getByText("Your account isn’t in an organisation yet")).toBeTruthy();
  expect(screen.getByText(/When an organisation adds new\.hire@birch\.ca/)).toBeTruthy();

  list = [organisation({ membership: { role: "employee" } })];
  await fireEvent.press(screen.getByText("Check again"));
  await waitFor(() => expect(app.getPathname()).toBe("/me"));
});

test("Sign out from the 0-organisation screen", async () => {
  server.use(...shellEndpoints({ organisations: [] }));
  const { session } = await signedInSession();
  const app = await renderApp({ session });
  await screen.findByTestId("no-organisations");
  await act(async () => {
    await fireEvent.press(screen.getByText("Sign out"));
  });
  await waitFor(() => expect(app.getPathname()).toBe("/sign-in"));
});
