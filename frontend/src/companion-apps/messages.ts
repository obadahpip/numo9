import { defineMessages } from "@/i18n";

/** Settings › Numo9 apps (W-02-T19 … T22): Numo9's own companion apps, never a marketplace. */
export const m = defineMessages({
  title: { id: "numo9Apps.title", defaultMessage: "Numo9 apps", description: "Heading" },
  intro: {
    id: "numo9Apps.intro",
    defaultMessage:
      "Apps built and run by Numo9 that extend your books. Each one lists exactly what it can read and change, and you can remove it in two clicks.",
    description: "Under the heading of the catalogue",
  },
  loadFailed: {
    id: "numo9Apps.loadFailed",
    defaultMessage: "Numo9 apps couldn't be loaded.",
    description: "Error state",
  },
  retry: { id: "numo9Apps.retry", defaultMessage: "Try again", description: "Button" },
  empty: {
    id: "numo9Apps.empty",
    defaultMessage: "No Numo9 apps yet",
    description: "Empty catalogue title",
  },
  emptyBody: {
    id: "numo9Apps.emptyBody",
    defaultMessage: "Numo9's own apps will appear here as they are released.",
    description: "Empty catalogue body",
  },
  filterLabel: {
    id: "numo9Apps.filterLabel",
    defaultMessage: "Show",
    description: "Accessible name of the filter chips",
  },
  filterAll: { id: "numo9Apps.filterAll", defaultMessage: "All apps", description: "Filter chip" },
  filterInstalled: {
    id: "numo9Apps.filterInstalled",
    defaultMessage: "Installed",
    description: "Filter chip",
  },
  filterAvailable: {
    id: "numo9Apps.filterAvailable",
    defaultMessage: "Not installed",
    description: "Filter chip",
  },
  noneInFilter: {
    id: "numo9Apps.noneInFilter",
    defaultMessage: "No apps match this filter.",
    description: "Filtered list empty",
  },
  listLabel: {
    id: "numo9Apps.listLabel",
    defaultMessage: "Numo9 apps — use the arrow keys to move between apps, Enter to open one",
    description: "Accessible name of the tile grid",
  },
  byNumo9: { id: "numo9Apps.byNumo9", defaultMessage: "By Numo9", description: "Publisher line" },
  stateInstalled: {
    id: "numo9Apps.state.installed",
    defaultMessage: "Installed",
    description: "Tile state",
  },
  stateSuspended: {
    id: "numo9Apps.state.suspended",
    defaultMessage: "Switched off",
    description: "Tile state: installed but suspended",
  },
  stateIncluded: {
    id: "numo9Apps.state.included",
    defaultMessage: "Included in your package",
    description: "Tile state",
  },
  stateAddon: {
    id: "numo9Apps.state.addon",
    defaultMessage: "Add-on — CAD {price}/month",
    description: "Tile state with the monthly price, e.g. 'Add-on — CAD 0.00/month'",
  },
  stateComingSoon: {
    id: "numo9Apps.state.comingSoon",
    defaultMessage: "Coming soon",
    description: "Tile state of a planned app",
  },
  stateUnavailable: {
    id: "numo9Apps.state.unavailable",
    defaultMessage: "Not available",
    description: "Tile state",
  },
  pendingConsent: {
    id: "numo9Apps.pendingConsent",
    defaultMessage: "Needs your approval",
    description: "Tile note: a new version asks for new permissions",
  },
  comingSoonNote: {
    id: "numo9Apps.comingSoonNote",
    defaultMessage: "Coming soon — {name}. Tell us what you need",
    description: "Link on a planned app's tile to the feedback form",
  },
  thisOrganisation: {
    id: "numo9Apps.thisOrganisation",
    defaultMessage: "this organisation",
    description: "Used in sentences: '… in this organisation'",
  },
  open: { id: "numo9Apps.open", defaultMessage: "Open {name}", description: "Tile link name" },
});
