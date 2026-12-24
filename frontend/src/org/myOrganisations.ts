import { useEffect, useState } from "react";

/**
 * Organisations the signed-in user can access (A-01-T14), from `GET /api/v1/me/organisations`
 * (A-01-T13). The response is cached for the page session so moving between modules doesn't
 * refetch it; a failed request is not cached, so "Try again" asks the server again.
 */
export const MY_ORGANISATIONS_URL = "/api/v1/me/organisations";

/** One entry of `GET /api/v1/me/organisations` (MyOrganisationSerializer). */
export interface MyOrganisation {
  id: string;
  name: string;
  status: string;
  time_zone: string;
  /** Default language of the organisation's documents (A-10-T14): "en-ca" | "fr-ca". */
  locale?: string;
  membership: { role: string } | null;
  via_practices: {
    practice_id: string;
    practice_name: string;
    practice_role: string;
    assignment_role: string;
    assigned_staff: boolean;
  }[];
}

let cache: Promise<MyOrganisation[]> | undefined;

export function loadMyOrganisations(fetcher: typeof fetch = fetch): Promise<MyOrganisation[]> {
  cache ??= fetcher(MY_ORGANISATIONS_URL, {
    credentials: "same-origin",
    headers: { Accept: "application/json" },
  })
    .then(async (response) => {
      if (!response.ok) throw new Error(`${MY_ORGANISATIONS_URL} answered ${response.status}`);
      const body: unknown = await response.json();
      if (!Array.isArray(body)) throw new Error(`${MY_ORGANISATIONS_URL}: expected a list`);
      return body as MyOrganisation[];
    })
    .catch((error: unknown) => {
      cache = undefined;
      throw error;
    });
  return cache;
}

/** Forget the cached list (tests; after creating or leaving an organisation). */
export function resetMyOrganisations(): void {
  cache = undefined;
}

/**
 * The practice the user acts through for an organisation: none when the user is a direct member
 * (they act as themselves), otherwise the first practice giving access (alphabetical, as the API
 * orders them).
 */
export function actingPractice(
  org: MyOrganisation,
): MyOrganisation["via_practices"][number] | null {
  if (org.membership) return null;
  return org.via_practices[0] ?? null;
}

/** The practice whose directory "Open directory" opens: the first practice found, if any. */
export function directoryPractice(orgs: readonly MyOrganisation[]): string | undefined {
  for (const org of orgs) {
    const practice = org.via_practices[0];
    if (practice) return practice.practice_id;
  }
  return undefined;
}

/** Name of an organisation from the cached list; `undefined` until the list arrives (breadcrumbs). */
export function useOrganisationName(org: string | undefined): string | undefined {
  const [name, setName] = useState<string | undefined>(undefined);
  useEffect(() => {
    if (!org) return;
    let live = true;
    loadMyOrganisations().then(
      (orgs) => {
        if (live) setName(orgs.find((o) => o.id === org)?.name);
      },
      () => undefined,
    );
    return () => {
      live = false;
    };
  }, [org]);
  return name;
}

export interface OrganisationLookup {
  /** The organisation, once the list arrived and it is in it. */
  organisation: MyOrganisation | undefined;
  /**
   * `true` / `false` once the list arrived — `false`: the address names an organisation the
   * person does not belong to (or that does not exist): the 404 page, never the app around an
   * error. `undefined` while loading or when the list could not be loaded.
   */
  known: boolean | undefined;
  /** A practice of the person (the one acting here first), for "Back to practice". */
  practice: { id: string; name: string } | undefined;
}

/** The organisation of the address in the person's own list (name, role, 404 decision). */
export function useOrganisationLookup(org: string | undefined): OrganisationLookup {
  const [state, setState] = useState<{ org: string; orgs: MyOrganisation[] } | null>(null);
  useEffect(() => {
    if (!org) return;
    let live = true;
    loadMyOrganisations().then(
      (orgs) => {
        if (live) setState({ org, orgs });
      },
      () => undefined,
    );
    return () => {
      live = false;
    };
  }, [org]);
  if (!org || state?.org !== org) {
    return { organisation: undefined, known: undefined, practice: undefined };
  }
  const organisation = state.orgs.find((entry) => entry.id === org);
  const via =
    (organisation && actingPractice(organisation)) ??
    organisation?.via_practices[0] ??
    state.orgs.flatMap((entry) => entry.via_practices)[0];
  return {
    organisation,
    known: organisation !== undefined,
    practice: via ? { id: via.practice_id, name: via.practice_name } : undefined,
  };
}
