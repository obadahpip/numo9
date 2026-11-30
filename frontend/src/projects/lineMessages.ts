import { defineMessages } from "@/i18n";

/** The Project column of the document line grid (J-01-T08). */
export const plm = defineMessages({
  project: {
    id: "projects.lines.project",
    defaultMessage: "Project",
    description: "Optional column of the document line grid: the line's project",
  },
  noProjects: {
    id: "projects.lines.noProjects",
    defaultMessage: "No matching projects",
    description: "Project picker: nothing matches the typed text",
  },
  onHold: {
    id: "projects.lines.onHold",
    defaultMessage: "On hold",
    description: "Badge of an on-hold project in the picker",
  },
});
