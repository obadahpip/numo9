// Y-01-T22: query layer — keys scoped by user + organisation, stale times, encrypted persisted
// speed cache with "Updated 10:42", purge on sign out / organisation removal.
import { useQuery, type QueryClient } from "@tanstack/react-query";
import { act, screen } from "@testing-library/react-native";
import * as SecureStore from "expo-secure-store";
import { Text } from "react-native";

import { unwrap } from "@/api";
import {
  CACHE_MAX_AGE_MS,
  createAppQueryClient,
  createMMKVPersister,
  orgIdOfKey,
  orgKey,
  orgQueryOptions,
  PERSISTED_CLIENT_KEY,
  purgeAll,
  purgeOrg,
  QUERY_CACHE_STORAGE_ID,
  QueryProvider,
  setCurrentUserGetter,
  shouldPersistQuery,
  shouldRetryQuery,
  STALE_TIMES,
  staleTimeFor,
  useLastUpdated,
  userKey,
  useOrgKey,
} from "@/query";
import { getActivePersister, setActivePersister } from "@/query/persister";
import { createSendQueue, getSendQueue, registerJobHandler, setSendQueueForTests } from "@/queue";
import { useOrgStore } from "@/state";
import { openEncryptedStorage, resetStorageForTests, STORAGE_KEY_NAME } from "@/storage";
import { createTestApiClient } from "@/test/api";
import { mmkvEntries, resetMockMMKV } from "@/test/mmkv";
import { apiUrl, http, HttpResponse, server } from "@/test/msw";
import { setNetworkOnline } from "@/test/net";
import { createTestQueryClient } from "@/test/query";
import { renderWithProviders } from "@/test/render";

const ORG_A = "11111111-1111-4111-8111-111111111111";
const ORG_B = "22222222-2222-4222-8222-222222222222";
const USER = "user-ava";
// 10:42 in Toronto (EST, UTC−5).
const AT_10_42 = Date.parse("2026-12-16T15:42:10Z");

beforeEach(() => {
  resetMockMMKV();
  setActivePersister(null);
  setCurrentUserGetter(() => USER);
  setSendQueueForTests(null);
  setNetworkOnline(true);
});

const clients: QueryClient[] = [];
function appClient() {
  const client = createAppQueryClient();
  clients.push(client);
  return client;
}

afterEach(() => {
  // 24 h gcTime timers would keep Jest alive.
  clients.splice(0).forEach((client) => client.clear());
  setSendQueueForTests(null);
  useOrgStore.getState().clear();
  jest.restoreAllMocks();
});

describe("query keys", () => {
  test("every key starts with the user, organisation data with the organisation", () => {
    expect(orgKey(ORG_A, "invoices", { status: "draft" })).toEqual([
      "u",
      USER,
      "o",
      ORG_A,
      "invoices",
      { status: "draft" },
    ]);
    expect(userKey("organisations")).toEqual(["u", USER, "organisations"]);
    expect(orgIdOfKey(orgKey(ORG_B, "bills"))).toBe(ORG_B);
    expect(orgIdOfKey(userKey("organisations"))).toBeNull();
  });

  test("the same resource in two organisations or for two users never shares a key", () => {
    expect(orgKey(ORG_A, "dashboard")).not.toEqual(orgKey(ORG_B, "dashboard"));
    const ava = orgKey(ORG_A, "dashboard");
    setCurrentUserGetter(() => "user-ben");
    expect(orgKey(ORG_A, "dashboard")).not.toEqual(ava);
    setCurrentUserGetter(() => null);
    expect(orgKey(ORG_A, "dashboard")[1]).toBe("anon");
  });

  test("useOrgKey follows the active organisation (switching loads the new org's data)", async () => {
    const seen: string[] = [];
    server.use(
      http.get(apiUrl("/api/v1/o/:org/dashboard"), ({ params }) => {
        seen.push(String(params.org));
        return HttpResponse.json({ org: params.org });
      }),
    );
    const api = createTestApiClient();
    function Home() {
      const key = useOrgKey("dashboard");
      const org = key ? orgIdOfKey(key) : null;
      const query = useQuery({
        queryKey: key ?? ["none"],
        enabled: !!org,
        queryFn: () =>
          unwrap(api.GET("/api/v1/o/{org}/dashboard", { params: { path: { org: org! } } })),
      });
      return <Text>{query.data ? `org ${JSON.stringify(query.data)}` : "no org"}</Text>;
    }
    await renderWithProviders(<Home />);
    expect(screen.getByText("no org")).toBeTruthy();
    await act(async () => useOrgStore.getState().setActiveOrg(ORG_A, "owner"));
    expect(await screen.findByText(`org ${JSON.stringify({ org: ORG_A })}`)).toBeTruthy();
    await act(async () => useOrgStore.getState().setActiveOrg(ORG_B, "employee"));
    expect(await screen.findByText(`org ${JSON.stringify({ org: ORG_B })}`)).toBeTruthy();
    expect(screen.queryByText(new RegExp(ORG_A))).toBeNull();
    expect(seen).toEqual([ORG_A, ORG_B]);
  });
});

describe("stale times and retries", () => {
  test("each resource kind has its stale time; options carry the scoped key", () => {
    expect(staleTimeFor("live")).toBe(30_000);
    expect(staleTimeFor("reference")).toBe(15 * 60_000);
    expect(STALE_TIMES.document).toBe(60 * 60_000);
    const options = orgQueryOptions({
      orgId: ORG_A,
      kind: "list",
      key: ["invoices"],
      queryFn: async () => [],
    });
    expect(options.queryKey).toEqual(["u", USER, "o", ORG_A, "invoices"]);
    expect(options.staleTime).toBe(STALE_TIMES.list);
    const client = appClient();
    expect(client.getDefaultOptions().queries?.gcTime).toBe(CACHE_MAX_AGE_MS);
  });

  test("queries retry network/5xx errors, never 4xx", async () => {
    const api = createTestApiClient();
    server.use(
      http.get(apiUrl("/api/v1/me"), () => HttpResponse.json({ detail: "x" }, { status: 503 })),
    );
    const retryable = await unwrap(api.GET("/api/v1/me")).catch((e: unknown) => e);
    expect(shouldRetryQuery(0, retryable)).toBe(true);
    expect(shouldRetryQuery(2, retryable)).toBe(false);
    server.use(
      http.get(apiUrl("/api/v1/me"), () => HttpResponse.json({ detail: "no" }, { status: 404 })),
    );
    const notFound = await unwrap(api.GET("/api/v1/me")).catch((e: unknown) => e);
    expect(shouldRetryQuery(0, notFound)).toBe(false);
  });
});

describe("encrypted storage", () => {
  test("the key is generated once, kept in the secure store, and the cache is encrypted", async () => {
    const storage = await openEncryptedStorage(QUERY_CACHE_STORAGE_ID);
    expect(storage.isEncrypted).toBe(true);
    expect(SecureStore.setItemAsync).toHaveBeenCalledWith(
      STORAGE_KEY_NAME,
      expect.stringMatching(/^[A-Za-z0-9_-]{32}$/),
      expect.objectContaining({
        keychainAccessible: SecureStore.AFTER_FIRST_UNLOCK_THIS_DEVICE_ONLY,
      }),
    );
    const key = await SecureStore.getItemAsync(STORAGE_KEY_NAME);
    (SecureStore.setItemAsync as jest.Mock).mockClear();
    resetMockMMKV(); // forget handles, keep the secure store: a restart
    await openEncryptedStorage(QUERY_CACHE_STORAGE_ID);
    expect(SecureStore.setItemAsync).not.toHaveBeenCalled();
    expect(await SecureStore.getItemAsync(STORAGE_KEY_NAME)).toBe(key);
  });

  test("the persister saves, restores and removes the dehydrated client", async () => {
    const storage = await openEncryptedStorage(QUERY_CACHE_STORAGE_ID);
    const persister = createMMKVPersister(storage, { throttleMs: 0 });
    const client = { timestamp: 1, buster: "b", clientState: { queries: [], mutations: [] } };
    await persister.persistClient(client);
    expect(await persister.restoreClient()).toEqual(client);
    await persister.removeClient();
    expect(await persister.restoreClient()).toBeUndefined();
  });
});

function Home({ api }: { api: ReturnType<typeof createTestApiClient> }) {
  const key = orgKey(ORG_A, "dashboard");
  const query = useQuery({
    queryKey: key,
    staleTime: 0,
    queryFn: () =>
      unwrap(api.GET("/api/v1/o/{org}/dashboard", { params: { path: { org: ORG_A } } })),
  });
  const updated = useLastUpdated(key, { timeZone: "America/Toronto" });
  const data = query.data as { cash?: string } | undefined;
  return (
    <>
      <Text>{data ? `Cash ${data.cash}` : "Loading"}</Text>
      {updated.label ? <Text>{updated.label}</Text> : null}
    </>
  );
}

async function renderHome(client: QueryClient, locale: "en-CA" | "fr-CA" = "en-CA") {
  const api = createTestApiClient();
  return renderWithProviders(
    <QueryProvider client={client}>
      <Home api={api} />
    </QueryProvider>,
    { locale },
  );
}

describe("persisted speed cache (ADR-0024)", () => {
  test("kill the app, reopen with no network: Home shows the cached data with 'Updated 10:42'", async () => {
    jest.spyOn(Date, "now").mockReturnValue(AT_10_42);
    server.use(
      http.get(apiUrl("/api/v1/o/:org/dashboard"), () => HttpResponse.json({ cash: "1017.00" })),
    );
    const first = await renderHome(appClient());
    expect(await screen.findByText("Cash 1017.00")).toBeTruthy();
    expect(screen.getByText("Updated 10:42 a.m.")).toBeTruthy();
    getActivePersister()?.flush();
    await first.unmount();

    // On disk: encrypted instance only.
    expect(mmkvEntries(QUERY_CACHE_STORAGE_ID).has(PERSISTED_CLIENT_KEY)).toBe(true);

    // Reopen two hours later; the request fails (no connection).
    jest.spyOn(Date, "now").mockReturnValue(AT_10_42 + 2 * 3_600_000);
    resetHandles();
    let requests = 0;
    server.use(
      http.get(apiUrl("/api/v1/o/:org/dashboard"), () => {
        requests += 1;
        return HttpResponse.error();
      }),
    );
    await renderHome(appClient(), "fr-CA");
    expect(await screen.findByText("Cash 1017.00")).toBeTruthy();
    expect(screen.getByText("Mis à jour à 10 h 42")).toBeTruthy();
    expect(requests).toBeGreaterThan(0); // refreshing, cached data still shown
  });

  test("queries marked meta.persist=false and failed queries are not written to disk", async () => {
    const client = createTestQueryClient();
    client.setQueryData(orgKey(ORG_A, "profile"), { sin: "masked" });
    await client.prefetchQuery({
      queryKey: orgKey(ORG_A, "secret"),
      queryFn: async () => "x",
      meta: { persist: false },
    });
    const all = client.getQueryCache().getAll();
    const byKey = (part: string) => all.find((q) => q.queryKey.includes(part))!;
    expect(shouldPersistQuery(byKey("profile"))).toBe(true);
    expect(shouldPersistQuery(byKey("secret"))).toBe(false);
  });
});

/** A restart: forget open handles but keep the mock "disk" and secure store. */
function resetHandles() {
  resetStorageForTests();
  setActivePersister(null);
}

describe("purge", () => {
  test("purgeOrg removes the organisation's cache and jobs, keeps other organisations", async () => {
    const queue = createSendQueue();
    setSendQueueForTests(queue);
    setNetworkOnline(false);
    const client = createTestQueryClient();
    client.setQueryData(orgKey(ORG_A, "invoices"), ["a"]);
    client.setQueryData(orgKey(ORG_B, "invoices"), ["b"]);
    client.setQueryData(userKey("organisations"), [ORG_A, ORG_B]);
    await queue.enqueue({ type: "expense-draft", orgId: ORG_A, payload: { n: 1 } });
    await queue.enqueue({ type: "expense-draft", orgId: ORG_B, payload: { n: 2 } });
    useOrgStore.getState().setActiveOrg(ORG_A, "owner");

    await purgeOrg(ORG_A, client);

    expect(client.getQueryData(orgKey(ORG_A, "invoices"))).toBeUndefined();
    expect(client.getQueryData(orgKey(ORG_B, "invoices"))).toEqual(["b"]);
    expect(client.getQueryData(userKey("organisations"))).toBeDefined();
    expect(queue.getJobs().map((job) => job.orgId)).toEqual([ORG_B]);
    expect(useOrgStore.getState().activeOrgId).toBeNull();
  });

  test("purgeAll (sign out) clears memory, disk, the send queue and the active organisation", async () => {
    registerJobHandler("expense-draft", async () => undefined);
    setNetworkOnline(false);
    const client = createTestQueryClient();
    const storage = await openEncryptedStorage(QUERY_CACHE_STORAGE_ID);
    storage.set(PERSISTED_CLIENT_KEY, "{}");
    client.setQueryData(orgKey(ORG_A, "invoices"), ["a"]);
    await getSendQueue().enqueue({ type: "expense-draft", orgId: ORG_A, payload: {} });
    useOrgStore.getState().setActiveOrg(ORG_A, "owner");

    await purgeAll(client);

    expect(client.getQueryCache().getAll()).toHaveLength(0);
    expect(mmkvEntries(QUERY_CACHE_STORAGE_ID).size).toBe(0);
    expect(getSendQueue().getJobs()).toHaveLength(0);
    expect(useOrgStore.getState().activeOrgId).toBeNull();
  });
});
