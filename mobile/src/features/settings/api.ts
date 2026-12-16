// Y-02-T44: the Settings screen's calls.
//
//   GET/PATCH /api/v1/mobile/preferences {show_amounts}   amounts on the lock screen (push)
//   PATCH /api/v1/me {locale}                              the profile language (web + emails)
//   GET /api/v1/mobile/devices, DELETE …/{id}             sign out every device
//   GET/POST /api/v1/support/account-deletion             the account-deletion request
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { NotFoundError, unwrap, type ApiClient, type Schema } from "@/api";
import { userKey, STALE_TIMES } from "@/query";
import { useApi } from "@/shell/api";

export type MobilePreferences = Schema<"MobilePreferences">;
export type AccountDeletion = Schema<"AccountDeletion">;

export const mobilePreferencesKey = () => userKey("mobile", "preferences");
export const accountDeletionKey = () => userKey("support", "account-deletion");

export function useMobilePreferences() {
  const api = useApi();
  return useQuery({
    queryKey: mobilePreferencesKey(),
    queryFn: () => unwrap(api.GET("/api/v1/mobile/preferences")),
    staleTime: STALE_TIMES.profile,
  });
}

export function useSetShowAmounts() {
  const api = useApi();
  const client = useQueryClient();
  return useMutation({
    mutationFn: (show: boolean) =>
      unwrap(api.PATCH("/api/v1/mobile/preferences", { body: { show_amounts: show } })),
    onMutate: async (show) => {
      await client.cancelQueries({ queryKey: mobilePreferencesKey() });
      const previous = client.getQueryData<MobilePreferences>(mobilePreferencesKey());
      client.setQueryData<MobilePreferences>(mobilePreferencesKey(), { show_amounts: show });
      return { previous };
    },
    onError: (_error, _show, context) => {
      if (context?.previous) client.setQueryData(mobilePreferencesKey(), context.previous);
    },
    onSuccess: (data) => client.setQueryData(mobilePreferencesKey(), data),
  });
}

export function patchProfileLocale(api: ApiClient, locale: "en-ca" | "fr-ca") {
  return unwrap(api.PATCH("/api/v1/me", { body: { locale } }));
}

/**
 * Sign every other device out (DELETE /api/v1/mobile/devices/{id} revokes all the tokens of that
 * sign-in); the caller then signs this one out (session.signOut revokes the current device).
 * A device already gone (404) counts as signed out; any other failure is thrown.
 */
export async function signOutOtherDevices(api: ApiClient): Promise<number> {
  const { results } = await unwrap(api.GET("/api/v1/mobile/devices"));
  let ended = 0;
  for (const device of results) {
    if (device.is_current) continue;
    try {
      await unwrap(
        api.DELETE("/api/v1/mobile/devices/{public_id}", {
          params: { path: { public_id: device.id } },
        }),
      );
      ended += 1;
    } catch (error) {
      if (!(error instanceof NotFoundError)) throw error;
    }
  }
  return ended;
}

/** The open account-deletion request (null: none). */
export function useAccountDeletion() {
  const api = useApi();
  return useQuery({
    queryKey: accountDeletionKey(),
    queryFn: async () => {
      try {
        return await unwrap(api.GET("/api/v1/support/account-deletion"));
      } catch (error) {
        if (error instanceof NotFoundError) return null;
        throw error;
      }
    },
    staleTime: STALE_TIMES.profile,
    meta: { persist: false },
  });
}

export function useRequestAccountDeletion() {
  const api = useApi();
  const client = useQueryClient();
  return useMutation({
    mutationFn: (input: {
      reason: string;
      org: string | null;
      appVersion: string;
      locale: string;
    }) =>
      unwrap(
        api.POST("/api/v1/support/account-deletion", {
          body: {
            reason: input.reason,
            context: { org: input.org, app_version: input.appVersion, locale: input.locale },
          },
        }),
      ),
    onSuccess: (data) => client.setQueryData(accountDeletionKey(), data),
  });
}
