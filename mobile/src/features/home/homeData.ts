// Y-02-T05: the owner Home's data — one GET /api/v1/mobile/home for every card (the speed cache
// shows the last answer at start), and a per-card retry that asks for that card only
// (`?sections=tax_due`) and merges it into the cached answer: a card that failed is retried
// without reloading — or breaking — the others.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { unwrap, type Schema } from "@/api";
import { orgKey, STALE_TIMES, userKey } from "@/query";
import { useApi } from "@/shell/api";

export type MobileHome = Schema<"MobileHome">;
export type HomeSections = Schema<"MobileHomeSections">;
export type HomeSectionName = keyof HomeSections;

/** The cards in Home order (Bank balances first — gap-04). */
export const HOME_SECTION_NAMES = [
  "bank_accounts",
  "needs_you",
  "money_in_out",
  "invoices_owed",
  "bills_to_pay",
  "tax_due",
  "loans",
  "sku_highlights",
] as const satisfies readonly HomeSectionName[];

/** The `sections` query of the Home request (every card). */
export const HOME_SECTIONS = HOME_SECTION_NAMES.join(",");

export const ownerHomeKey = (orgId: string) => orgKey(orgId, "mobile", "home", HOME_SECTIONS);

export function useOwnerHome(orgId: string | null) {
  const api = useApi();
  return useQuery({
    queryKey: orgId ? ownerHomeKey(orgId) : userKey("mobile", "home", "none"),
    queryFn: () =>
      unwrap(
        api.GET("/api/v1/mobile/home", {
          params: {
            header: { "X-Numo9-Org": orgId as string },
            query: { sections: HOME_SECTIONS },
          },
        }),
      ),
    enabled: !!orgId,
    staleTime: STALE_TIMES.live,
  });
}

/** One envelope of the home answer, as the server may send it (`data` / `gated` / … optional). */
export interface SectionEnvelope<D> {
  state: "ok" | "gated" | "forbidden" | "error";
  data?: D | null;
  gated?: Schema<"MobileGate"> | null;
  forbidden?: Schema<"MobileForbidden"> | null;
  error?: Schema<"MobileSectionError"> | null;
}

/** Retry one card: fetch `?sections=<name>` and merge it into the cached Home. */
export function useRetrySection(orgId: string | null, name: HomeSectionName) {
  const api = useApi();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async () => {
      const fresh = await unwrap(
        api.GET("/api/v1/mobile/home", {
          params: {
            header: { "X-Numo9-Org": orgId as string },
            query: { sections: name },
          },
        }),
      );
      return fresh.sections[name];
    },
    onSuccess: (envelope) => {
      if (!orgId || !envelope) return;
      queryClient.setQueryData<MobileHome>(ownerHomeKey(orgId), (old) =>
        old ? { ...old, sections: { ...old.sections, [name]: envelope } } : old,
      );
    },
  });
}
