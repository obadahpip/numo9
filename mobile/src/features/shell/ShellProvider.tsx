// Y-01-T20 / T21: the signed-in shell's state — the person's organisations, the active one, the
// experiences they have there and the one shown.
//
//   const { activeOrg, experience, experiences, setExperience, switchOrg } = useShell();
//
// - The organisations come from GET /api/v1/me/organisations. With one organisation it becomes
//   the active one by itself; an active organisation that is no longer in the list (access
//   removed) is forgotten with its cached data and queued jobs (purgeOrg) and the person chooses
//   again. The active organisation and the role are kept in @/state (persisted: the app reopens in
//   the last organisation).
// - switchOrg(org): the new organisation becomes active. Every query key carries the organisation
//   id (orgKey), so nothing of the previous organisation is shown: screens re-render with the new
//   keys and load (or read that organisation's own cache).
import { useQueryClient } from "@tanstack/react-query";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";

import { useSession } from "@/auth";
import { purgeOrg } from "@/query";
import { useShellPrefs, type Experience } from "@/shell/prefs";
import { useOrgStore } from "@/state";

import {
  needsEmployeeCheck,
  experiencesFor,
  EXPERIENCE_HOME,
  tabsForRole,
  type TabSpec,
} from "./roles";
import { useEmployeeCheck, useOrganisations, type MyOrganisation } from "./organisations";
import { useMyPermissions } from "./permissions";

export type ShellStatus =
  /** No session, or the organisations are loading for the first time. */
  | "loading"
  /** The organisation list failed (and nothing is cached). */
  | "error"
  /** The person belongs to no organisation yet (invited, not set up). */
  | "noOrganisations"
  /** Several organisations and none chosen yet: show the chooser. */
  | "chooseOrganisation"
  /** An active organisation and an experience. */
  | "ready";

export interface ShellValue {
  status: ShellStatus;
  organisations: readonly MyOrganisation[];
  error: unknown;
  refetch: () => void;
  refetching: boolean;
  activeOrg: MyOrganisation | null;
  /** The experiences available in the active organisation (both → role switcher). */
  experiences: readonly Experience[];
  /** The experience shown. */
  experience: Experience | null;
  setExperience: (experience: Experience) => void;
  /** The tabs of the experience shown (tabsForRole). */
  tabs: readonly TabSpec[];
  /** "/home" or "/me". */
  homeRoute: "/home" | "/me" | null;
  switchOrg: (org: MyOrganisation, experience?: Experience) => void;
  /** The organisation switcher sheet (header avatar, More › Switch organisation). */
  orgSwitcherVisible: boolean;
  openOrgSwitcher: () => void;
  closeOrgSwitcher: () => void;
}

const ShellContext = createContext<ShellValue | null>(null);

export function ShellProvider({ children }: { children: ReactNode }) {
  const status = useSession((s) => s.status);
  const signedIn = status === "signedIn";
  const queryClient = useQueryClient();
  const orgs = useOrganisations(signedIn);
  const activeOrgId = useOrgStore((s) => s.activeOrgId);
  const experienceByOrg = useShellPrefs((s) => s.experienceByOrg);
  const [orgSwitcherVisible, setOrgSwitcherVisible] = useState(false);
  const openOrgSwitcher = useCallback(() => setOrgSwitcherVisible(true), []);
  const closeOrgSwitcher = useCallback(() => setOrgSwitcherVisible(false), []);

  const organisations = useMemo(() => orgs.data ?? [], [orgs.data]);
  const activeOrg = organisations.find((o) => o.id === activeOrgId) ?? null;

  // Keep the active organisation valid against the list.
  useEffect(() => {
    if (!orgs.data) return;
    const list = orgs.data;
    const { activeOrgId: current, role, setActiveOrg } = useOrgStore.getState();
    const found = current ? list.find((o) => o.id === current) : undefined;
    if (current && !found) {
      void purgeOrg(current, queryClient);
    }
    if (found) {
      const serverRole = found.membership?.role ?? null;
      if (serverRole !== role) setActiveOrg(found.id, serverRole);
    } else if (list.length === 1 && list[0]) {
      setActiveOrg(list[0].id, list[0].membership?.role ?? null);
    }
  }, [orgs.data, queryClient]);

  const checkNeeded = needsEmployeeCheck(activeOrg);
  const employeeCheck = useEmployeeCheck(activeOrg?.id ?? null, signedIn && checkNeeded);
  const experiences = useMemo(
    () => experiencesFor(activeOrg, employeeCheck.data === true),
    [activeOrg, employeeCheck.data],
  );
  const preferred = activeOrg ? experienceByOrg[activeOrg.id] : undefined;
  const experience: Experience | null =
    preferred && experiences.includes(preferred) ? preferred : (experiences[0] ?? null);

  const setExperience = useCallback(
    (next: Experience) => {
      if (activeOrg) useShellPrefs.getState().setExperience(activeOrg.id, next);
    },
    [activeOrg],
  );

  const switchOrg = useCallback((org: MyOrganisation, next?: Experience) => {
    useOrgStore.getState().setActiveOrg(org.id, org.membership?.role ?? null);
    if (next) useShellPrefs.getState().setExperience(org.id, next);
  }, []);

  let shellStatus: ShellStatus;
  if (!signedIn || (orgs.isPending && !orgs.isError)) shellStatus = "loading";
  else if (orgs.isError && !orgs.data) shellStatus = "error";
  else if (organisations.length === 0) shellStatus = "noOrganisations";
  else if (!activeOrg) shellStatus = organisations.length === 1 ? "loading" : "chooseOrganisation";
  // The first employee check decides between one experience and the switcher (cached later).
  else if (checkNeeded && employeeCheck.isPending && !employeeCheck.isError) {
    shellStatus = "loading";
  } else shellStatus = "ready";

  const role = activeOrg?.membership?.role ?? null;
  // Y-02-T46: the limited roles' tabs from the member's permissions (role defaults meanwhile).
  const permissions = useMyPermissions(
    activeOrg?.id ?? null,
    signedIn && experiences.includes("owner"),
  );
  const value = useMemo<ShellValue>(
    () => ({
      status: shellStatus,
      organisations,
      error: orgs.error,
      refetch: () => void orgs.refetch(),
      refetching: orgs.isFetching,
      activeOrg,
      experiences,
      experience,
      setExperience,
      tabs: experience ? tabsForRole(experience, role, permissions) : [],
      homeRoute: experience ? EXPERIENCE_HOME[experience] : null,
      switchOrg,
      orgSwitcherVisible,
      openOrgSwitcher,
      closeOrgSwitcher,
    }),
    // eslint-disable-next-line react-hooks/exhaustive-deps -- orgs.refetch is stable
    [
      shellStatus,
      organisations,
      orgs.error,
      orgs.isFetching,
      activeOrg,
      experiences,
      experience,
      setExperience,
      role,
      permissions,
      switchOrg,
      orgSwitcherVisible,
      openOrgSwitcher,
      closeOrgSwitcher,
    ],
  );
  return <ShellContext.Provider value={value}>{children}</ShellContext.Provider>;
}

/** The shell, or null outside a <ShellProvider> (components that also render alone). */
export function useOptionalShell(): ShellValue | null {
  return useContext(ShellContext);
}

export function useShell(): ShellValue {
  const value = useContext(ShellContext);
  if (!value) throw new Error("useShell() needs a <ShellProvider> above it");
  return value;
}
