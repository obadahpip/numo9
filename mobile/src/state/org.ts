// Y-01-T22 (prerequisite of the org switcher Y-01-T21): the active organisation and the user's
// role in it, persisted in MMKV so the app reopens in the last organisation.
//
//   const orgId = useOrgStore((s) => s.activeOrgId);
//   useOrgStore.getState().setActiveOrg(org.id, org.membership.role);
//   createApiClient({ tokens, activeOrg: getActiveOrgId });
//
// The role comes from the server (`/api/v1/me/organisations` membership); the app never derives
// it (ADR-0023). Switching organisation does not reuse cached data: every query key carries the
// organisation id (orgKey in @/query).
import { create } from "zustand";
import { createJSONStorage, persist, type StateStorage } from "zustand/middleware";

import type { ActiveOrgGetter, Schema } from "@/api";
import { stateStorage } from "@/storage";

export type OrgRole = Schema<"OrganisationRoleEnum">;

export interface OrgState {
  /** Public id (UUID) of the active organisation, or null (none chosen yet). */
  activeOrgId: string | null;
  /** The user's role in the active organisation (null: no membership, e.g. via a practice). */
  role: OrgRole | null;
  setActiveOrg: (orgId: string, role: OrgRole | null) => void;
  /** Forget the active organisation (sign out, organisation access removed). */
  clear: () => void;
}

export const ORG_STATE_KEY = "org";

const mmkvStateStorage: StateStorage = {
  getItem: (name) => stateStorage().getString(name) ?? null,
  setItem: (name, value) => stateStorage().set(name, value),
  removeItem: (name) => {
    stateStorage().remove(name);
  },
};

export const useOrgStore = create<OrgState>()(
  persist(
    (set) => ({
      activeOrgId: null,
      role: null,
      setActiveOrg: (orgId, role) => set({ activeOrgId: orgId, role }),
      clear: () => set({ activeOrgId: null, role: null }),
    }),
    {
      name: ORG_STATE_KEY,
      version: 1,
      storage: createJSONStorage(() => mmkvStateStorage),
      partialize: ({ activeOrgId, role }) => ({ activeOrgId, role }),
    },
  ),
);

/** The API client's ActiveOrgGetter (`X-Numo9-Org`). */
export const getActiveOrgId: ActiveOrgGetter = () => useOrgStore.getState().activeOrgId;

/** The active organisation id (re-renders when it changes). */
export function useActiveOrgId(): string | null {
  return useOrgStore((state) => state.activeOrgId);
}
