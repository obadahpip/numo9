// Y-02: the More tab's menu — a list of sections, each a list of entries (route + texts). Feature
// agents add their section (or entries) here; MoreTab renders them in this order. Texts are full
// i18n keys (each feature's own namespace).
import { BANKING_ROUTE } from "@/features/banking";
import type { IconName } from "@/ui";

export interface MoreEntry {
  key: string;
  /** i18n key of the row title and of its one-line hint. */
  title: string;
  hint: string;
  icon: IconName;
  /** Expo Router path the row opens. */
  href: string;
}

export interface MoreSection {
  key: string;
  /** i18n key of the section heading. */
  title: string;
  entries: readonly MoreEntry[];
}

/** Y-02-T09…T11 banking; Y-02-T35…T41: taxes, loans and inventory insights. */
export const MONEY_SECTION: MoreSection = {
  key: "money",
  title: "mobileMore.menu.title",
  entries: [
    {
      key: "banking",
      title: "mobileMore.menu.banking",
      hint: "mobileMore.menu.bankingHint",
      icon: "wallet",
      href: BANKING_ROUTE,
    },
    {
      key: "tax-payments",
      title: "mobileMore.menu.taxPayments",
      hint: "mobileMore.menu.taxPaymentsHint",
      icon: "calendar",
      href: "/tax-payments",
    },
    {
      key: "loans",
      title: "mobileMore.menu.loans",
      hint: "mobileMore.menu.loansHint",
      icon: "wallet",
      href: "/loans",
    },
    {
      key: "insights",
      title: "mobileMore.menu.insights",
      hint: "mobileMore.menu.insightsHint",
      icon: "sales",
      href: "/inventory/insights",
    },
    {
      key: "reorder",
      title: "mobileMore.menu.reorder",
      hint: "mobileMore.menu.reorderHint",
      icon: "inbox",
      href: "/inventory/reorder",
    },
  ],
};

/** Y-02-T36, Y-02-T37: the subscription (read-only) and the feature matrix. */
export const ACCOUNT_SECTION: MoreSection = {
  key: "account",
  title: "mobileMore.menu.accountTitle",
  entries: [
    {
      key: "subscription",
      title: "mobileMore.menu.subscription",
      hint: "mobileMore.menu.subscriptionHint",
      icon: "star",
      href: "/subscription",
    },
    {
      key: "package",
      title: "mobileMore.menu.package",
      hint: "mobileMore.menu.packageHint",
      icon: "document",
      href: "/subscription/features",
    },
  ],
};

/** Y-02-T44: the app's settings (language, app lock, privacy, notifications, sign out…). */
export const APP_SECTION: MoreSection = {
  key: "app",
  title: "mobileSettings.menu.title",
  entries: [
    {
      key: "settings",
      title: "mobileSettings.menu.settings",
      hint: "mobileSettings.menu.settingsHint",
      icon: "more",
      href: "/settings",
    },
  ],
};

export const MORE_SECTIONS: readonly MoreSection[] = [MONEY_SECTION, ACCOUNT_SECTION, APP_SECTION];
