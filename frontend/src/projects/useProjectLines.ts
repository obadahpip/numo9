"use client";

/**
 * Projects on document lines (J-01-T08): the projects the grid's optional Project column offers
 * (active and on hold — a line keeps showing its completed project) and its labels.
 * Without the projects feature or permission (402 / 403) the grid has no Project column.
 */
import type { PickerProject } from "@numo9/ui";
import { useEffect, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { projectsApi } from "./api";
import { plm } from "./lineMessages";

export interface ProjectLines {
  /** Undefined: no Project column (not in the package, no permission, or still loading). */
  projects: PickerProject[] | undefined;
  labels: { project: string; noProjects: string; projectOnHold: string };
}

export function useProjectLines(org: string): ProjectLines {
  const fm = useFormatMessage();
  const [projects, setProjects] = useState<PickerProject[] | undefined>(undefined);
  useEffect(() => {
    let cancelled = false;
    void projectsApi.list(org).then((r) => {
      if (cancelled) return;
      setProjects(
        r.status === 200 && Array.isArray(r.body?.results)
          ? r.body.results.map((p) => ({
              id: p.id,
              code: p.code,
              name: p.name,
              status: p.status,
              customer: p.customer?.name ?? null,
            }))
          : undefined,
      );
    });
    return () => {
      cancelled = true;
    };
  }, [org]);
  return {
    projects,
    labels: {
      project: fm(plm.project),
      noProjects: fm(plm.noProjects),
      projectOnHold: fm(plm.onHold),
    },
  };
}
