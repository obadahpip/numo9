// Y-01-T20: the shell's small persisted preferences (plain MMKV `numo9.state`, like the org store):
//
// - `profileLocale` — the signed-in person's language from `GET /api/v1/me` (`en-ca` / `fr-ca`),
//   so the next cold start speaks it before the network answers (I18nProvider profileLocale);
// - `experienceByOrg` — the experience a person with both roles chose last in each organisation
//   (owner tabs or employee tabs, ADR-0023).
//
// Forgotten at sign-out (the shell's sign-out hook).
import { create } from "zustand";
import { createJSONStorage, persist, type StateStorage } from "zustand/middleware";

import { stateStorage } from "@/storage";

export type Experience = "owner" | "employee";

export interface ShellPrefs {
  profileLocale: string | null;
  experienceByOrg: Record<string, Experience>;
  setProfileLocale: (locale: string | null) => void;
  setExperience: (orgId: string, experience: Experience) => void;
  clear: () => void;
}

export const SHELL_PREFS_KEY = "shell";

const mmkvStateStorage: StateStorage = {
  getItem: (name) => stateStorage().getString(name) ?? null,
  setItem: (name, value) => stateStorage().set(name, value),
  removeItem: (name) => {
    stateStorage().remove(name);
  },
};

export const useShellPrefs = create<ShellPrefs>()(
  persist(
    (set) => ({
      profileLocale: null,
      experienceByOrg: {},
      setProfileLocale: (profileLocale) => set({ profileLocale }),
      setExperience: (orgId, experience) =>
        set((state) => ({ experienceByOrg: { ...state.experienceByOrg, [orgId]: experience } })),
      clear: () => set({ profileLocale: null, experienceByOrg: {} }),
    }),
    {
      name: SHELL_PREFS_KEY,
      version: 1,
      storage: createJSONStorage(() => mmkvStateStorage),
      partialize: ({ profileLocale, experienceByOrg }) => ({ profileLocale, experienceByOrg }),
    },
  ),
);
