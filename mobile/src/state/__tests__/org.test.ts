// Y-01-T22 (org state): the active organisation persists in MMKV and feeds the API client.
import { unwrap } from "@/api";
import { getActiveOrgId, ORG_STATE_KEY, useOrgStore } from "@/state";
import { STATE_STORAGE_ID, stateStorage } from "@/storage";
import { createTestApiClient } from "@/test/api";
import { mmkvEntries } from "@/test/mmkv";
import { apiUrl, http, HttpResponse, server } from "@/test/msw";

const ORG_A = "11111111-1111-4111-8111-111111111111";
const ORG_B = "22222222-2222-4222-8222-222222222222";

afterEach(() => useOrgStore.getState().clear());

test("starts with no organisation", () => {
  expect(useOrgStore.getState()).toMatchObject({ activeOrgId: null, role: null });
  expect(getActiveOrgId()).toBeNull();
});

test("setActiveOrg persists the id and role in MMKV; clear() forgets them", () => {
  useOrgStore.getState().setActiveOrg(ORG_A, "owner");
  expect(getActiveOrgId()).toBe(ORG_A);
  const saved = JSON.parse(String(mmkvEntries(STATE_STORAGE_ID).get(ORG_STATE_KEY)));
  expect(saved.state).toEqual({ activeOrgId: ORG_A, role: "owner" });

  useOrgStore.getState().clear();
  const cleared = JSON.parse(String(mmkvEntries(STATE_STORAGE_ID).get(ORG_STATE_KEY)));
  expect(cleared.state).toEqual({ activeOrgId: null, role: null });
});

test("a restart restores the last organisation from MMKV", async () => {
  stateStorage().set(
    ORG_STATE_KEY,
    JSON.stringify({ state: { activeOrgId: ORG_B, role: "employee" }, version: 1 }),
  );
  await useOrgStore.persist.rehydrate();
  expect(useOrgStore.getState()).toMatchObject({ activeOrgId: ORG_B, role: "employee" });
});

test("getActiveOrgId is the API client's ActiveOrgGetter (X-Numo9-Org)", async () => {
  useOrgStore.getState().setActiveOrg(ORG_A, "admin");
  let header: string | null = null;
  server.use(
    http.get(apiUrl("/api/v1/me"), ({ request }) => {
      header = request.headers.get("X-Numo9-Org");
      return HttpResponse.json({ email: "ava@example.ca", name: "Ava" });
    }),
  );
  await unwrap(createTestApiClient({ activeOrg: getActiveOrgId }).GET("/api/v1/me"));
  expect(header).toBe(ORG_A);
});
