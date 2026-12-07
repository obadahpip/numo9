import { defineMessages } from "@/i18n";

/** The client portal's shell, organisation picker and not-found state (O-05-T02). */
export const ps = defineMessages({
  brand: {
    id: "portalShell.brand",
    defaultMessage: "Numo9 client portal",
    description: "Accessible name of the portal's home link (logo)",
  },
  nav: {
    id: "portalShell.nav",
    defaultMessage: "Portal",
    description: "Accessible name of the portal's main navigation",
  },
  navHome: {
    id: "portalShell.navHome",
    defaultMessage: "Home",
    description: "Portal navigation item: what needs you",
  },
  navApprovals: {
    id: "portalShell.navApprovals",
    defaultMessage: "To approve",
    description: "Portal navigation item: the approvals inbox",
  },
  navMoney: {
    id: "portalShell.navMoney",
    defaultMessage: "Money",
    description: "Portal navigation item: invoices, tax payments and loans",
  },
  navDocuments: {
    id: "portalShell.navDocuments",
    defaultMessage: "Documents",
    description: "Portal navigation item: document requests and signatures",
  },
  navMessages: {
    id: "portalShell.navMessages",
    defaultMessage: "Messages",
    description: "Portal navigation item: threads with the accountant",
  },
  navAccount: {
    id: "portalShell.navAccount",
    defaultMessage: "Account",
    description: "Portal navigation item: package and notification settings",
  },
  navCount: {
    id: "portalShell.navCount",
    defaultMessage: "{label} ({count})",
    description: "Navigation item with a waiting / unread count shown as text",
  },
  skip: {
    id: "portalShell.skip",
    defaultMessage: "Skip to content",
    description: "Skip link at the top of the portal",
  },
  openMenu: {
    id: "portalShell.openMenu",
    defaultMessage: "Open navigation",
    description: "Menu button on phones",
  },
  closeMenu: {
    id: "portalShell.closeMenu",
    defaultMessage: "Close navigation",
    description: "Menu button on phones when the drawer is open",
  },
  person: {
    id: "portalShell.person",
    defaultMessage: "{name} · {role}",
    description: "The signed-in person and their role in the organisation, top right",
  },
  fullApp: {
    id: "portalShell.fullApp",
    defaultMessage: "Open the full app",
    description: "Link from the portal to the organisation's full Numo9 app",
  },
  switcher: {
    id: "portalShell.switcher",
    defaultMessage: "Switch organisation",
    description: "Screen-reader prefix of the portal's organisation switcher",
  },
  switcherPanel: {
    id: "portalShell.switcherPanel",
    defaultMessage: "Your organisations",
    description: "Accessible name of the switcher panel",
  },
  switcherSearch: {
    id: "portalShell.switcherSearch",
    defaultMessage: "Search organisations",
    description: "Search box of the switcher",
  },
  switcherRecent: {
    id: "portalShell.switcherRecent",
    defaultMessage: "Recent",
    description: "Heading of the recently opened organisations",
  },
  switcherResults: {
    id: "portalShell.switcherResults",
    defaultMessage: "Results",
    description: "Heading of the search results",
  },
  switcherNone: {
    id: "portalShell.switcherNone",
    defaultMessage: "No organisations match.",
    description: "Switcher search found nothing",
  },
  switcherLoading: {
    id: "portalShell.switcherLoading",
    defaultMessage: "Loading organisations…",
    description: "Switcher while loading",
  },
  switcherError: {
    id: "portalShell.switcherError",
    defaultMessage: "Your organisations couldn't be loaded. Try again.",
    description: "Switcher load error",
  },
  switcherRetry: {
    id: "portalShell.switcherRetry",
    defaultMessage: "Try again",
    description: "Retry button",
  },
  switcherDirectory: {
    id: "portalShell.switcherDirectory",
    defaultMessage: "Open directory",
    description: "Directory link (hidden in the portal)",
  },
  switcherCurrent: {
    id: "portalShell.switcherCurrent",
    defaultMessage: "Current",
    description: "Marks the organisation that is open",
  },
  switcherMore: {
    id: "portalShell.switcherMore",
    defaultMessage: "Showing {shown} of {total}. Refine your search.",
    description: "Switcher when results are capped",
  },
  loading: {
    id: "portalShell.loading",
    defaultMessage: "Loading your portal…",
    description: "Portal shell while the session loads",
  },
  loadFailed: {
    id: "portalShell.loadFailed",
    defaultMessage: "Your portal couldn't be loaded. Make sure you're online, then try again.",
    description: "Portal shell when the session request failed",
  },
  retry: {
    id: "portalShell.retry",
    defaultMessage: "Try again",
    description: "Retry button",
  },
  notFoundTitle: {
    id: "portalShell.notFoundTitle",
    defaultMessage: "We can't find that portal",
    description:
      "Heading when the person may not open this organisation's portal (or it doesn't exist)",
  },
  notFoundBody: {
    id: "portalShell.notFoundBody",
    defaultMessage:
      "The address may be mistyped, or you don't have access to this organisation's portal. Ask its owner to invite you.",
    description: "Explanation on the portal's not-found state",
  },
  notFoundBack: {
    id: "portalShell.notFoundBack",
    defaultMessage: "See your portals",
    description: "Link from the not-found state to the portal picker",
  },
  pickerTitle: {
    id: "portalShell.pickerTitle",
    defaultMessage: "Your client portals",
    description: "Heading of the portal picker (person with several organisations)",
  },
  pickerIntro: {
    id: "portalShell.pickerIntro",
    defaultMessage: "Choose the organisation to open.",
    description: "Under the picker heading",
  },
  pickerRole: {
    id: "portalShell.pickerRole",
    defaultMessage: "Your role: {role}",
    description: "Under an organisation in the picker",
  },
  pickerEmpty: {
    id: "portalShell.pickerEmpty",
    defaultMessage:
      "You don't have a client portal yet. When an organisation's owner invites you, it appears here.",
    description: "Picker when the person has no portal membership",
  },
  noPractice: {
    id: "portalShell.noPractice",
    defaultMessage:
      "No accounting practice serves this organisation yet, so there are no requests, letters or messages from an accountant here.",
    description: "Shown in practice sections (documents, messages) when no practice is assigned",
  },
  languageOther: {
    id: "portalShell.languageOther",
    defaultMessage: "Français",
    description: "Language button: the other language's own name (switches the portal to it)",
  },
  languageLabel: {
    id: "portalShell.languageLabel",
    defaultMessage: "Switch to French",
    description: "Accessible name of the language button",
  },
});
