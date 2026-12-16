// Y-02-T42: the person's mobile preferences.
//
//   GET/PATCH /api/v1/mobile/preferences {show_amounts}   amounts on the lock screen (push)
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { unwrap, type Schema } from "@/api";
import { userKey, STALE_TIMES } from "@/query";
import { useApi } from "@/shell/api";

export type MobilePreferences = Schema<"MobilePreferences">;

export const mobilePreferencesKey = () => userKey("mobile", "preferences");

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
