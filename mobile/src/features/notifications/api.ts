// Y-02-T42: the notifications centre's calls (A-07 in-app notifications, per organisation).
//
//   GET  /api/v1/o/{org}/notifications?before=<id>   pages (newest first), unread_count, next
//   POST /api/v1/o/{org}/notifications/{id}/read     one read
//   POST /api/v1/o/{org}/notifications/read-all      all read
//   GET/PATCH /api/v1/o/{org}/notifications/preferences {category, push}
import {
  useInfiniteQuery,
  useMutation,
  useQuery,
  useQueryClient,
  type InfiniteData,
} from "@tanstack/react-query";

import { unwrap, type Schema } from "@/api";
import { unreadCountKey } from "@/features/shell/ShellHeader";
import { orgKey, STALE_TIMES, userKey } from "@/query";
import { useApi } from "@/shell/api";

export type AppNotification = Schema<"Notification">;
export type NotificationPage = Schema<"NotificationPage">;
export type NotificationPreference = Schema<"Preference">;
export type NotificationCategory = Schema<"CategoryDd3Enum">;

export const PAGE_SIZE = 30;
export const notificationsKey = (org: string) => orgKey(org, "notifications", "list");
export const notificationPrefsKey = (org: string) => orgKey(org, "notifications", "preferences");

export function useNotifications(org: string | null) {
  const api = useApi();
  const client = useQueryClient();
  return useInfiniteQuery({
    queryKey: org ? notificationsKey(org) : userKey("notifications", "none"),
    queryFn: async ({ pageParam }) => {
      const page = await unwrap(
        api.GET("/api/v1/o/{org}/notifications", {
          params: {
            path: { org: org as string },
            query: { limit: PAGE_SIZE, ...(pageParam ? { before: pageParam } : {}) },
          },
        }),
      );
      // The bell's count follows the list (one source of truth for both).
      if (org) client.setQueryData(unreadCountKey(org), page.unread_count);
      return page;
    },
    initialPageParam: null as string | null,
    getNextPageParam: (last) => last.next ?? null,
    enabled: !!org,
    staleTime: STALE_TIMES.live,
  });
}

type Pages = InfiniteData<NotificationPage, string | null>;

function markInCache(pages: Pages | undefined, read: (n: AppNotification) => boolean) {
  if (!pages) return pages;
  const now = new Date().toISOString();
  return {
    ...pages,
    pages: pages.pages.map((page) => ({
      ...page,
      results: page.results.map((n) =>
        !n.read && read(n) ? { ...n, read: true, read_at: now } : n,
      ),
    })),
  };
}

/** Mark one notification read (optimistic: the dot and the bell's count go at once). */
export function useMarkRead(org: string | null) {
  const api = useApi();
  const client = useQueryClient();
  return useMutation({
    mutationFn: (id: string) =>
      unwrap(
        api.POST("/api/v1/o/{org}/notifications/{public_id}/read", {
          params: { path: { org: org as string, public_id: id } },
        }),
      ),
    onMutate: (id) => {
      if (!org) return;
      client.setQueryData<Pages>(notificationsKey(org), (pages) =>
        markInCache(pages, (n) => n.id === id),
      );
      client.setQueryData<number>(unreadCountKey(org), (count) =>
        count === undefined ? count : Math.max(0, count - 1),
      );
    },
    onSettled: () => {
      if (org) void client.invalidateQueries({ queryKey: unreadCountKey(org) });
    },
  });
}

export function useMarkAllRead(org: string | null) {
  const api = useApi();
  const client = useQueryClient();
  return useMutation({
    mutationFn: () =>
      unwrap(
        api.POST("/api/v1/o/{org}/notifications/read-all", {
          params: { path: { org: org as string } },
          body: {},
        }),
      ),
    onSuccess: (result) => {
      if (!org) return;
      client.setQueryData<Pages>(notificationsKey(org), (pages) => markInCache(pages, () => true));
      client.setQueryData<number>(unreadCountKey(org), result.unread_count);
    },
  });
}

export function useNotificationPreferences(org: string | null) {
  const api = useApi();
  return useQuery({
    queryKey: org ? notificationPrefsKey(org) : userKey("notifications", "preferences", "none"),
    queryFn: async () =>
      (
        await unwrap(
          api.GET("/api/v1/o/{org}/notifications/preferences", {
            params: { path: { org: org as string } },
          }),
        )
      ).results,
    enabled: !!org,
    staleTime: STALE_TIMES.profile,
  });
}

/** Push on / off for one type (optimistic; rolled back on error). */
export function useSetPushPreference(org: string | null) {
  const api = useApi();
  const client = useQueryClient();
  return useMutation({
    mutationFn: (input: { category: NotificationCategory; push: boolean }) =>
      unwrap(
        api.PATCH("/api/v1/o/{org}/notifications/preferences", {
          params: { path: { org: org as string } },
          body: input,
        }),
      ),
    onMutate: ({ category, push }) => {
      if (!org) return { previous: undefined };
      const key = notificationPrefsKey(org);
      const previous = client.getQueryData<NotificationPreference[]>(key);
      client.setQueryData<NotificationPreference[]>(key, (rows) =>
        rows?.map((row) => (row.category === category ? { ...row, push } : row)),
      );
      return { previous };
    },
    onError: (_error, _input, context) => {
      if (org && context?.previous) {
        client.setQueryData(notificationPrefsKey(org), context.previous);
      }
    },
    onSuccess: (saved) => {
      if (!org) return;
      client.setQueryData<NotificationPreference[]>(notificationPrefsKey(org), (rows) =>
        rows?.map((row) => (row.category === saved.category ? saved : row)),
      );
    },
  });
}
