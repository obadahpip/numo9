/**
 * Website navigation (Q-01-T08, sitemap of Q-01-T01): the five products of the mega-nav, the main
 * links, the footer columns. Paths are inside the locale tree (`webPath(segment, path)` adds
 * `/en` or `/fr`); app paths (`/login`) are absolute.
 */
import { defineMessages, type MessageDescriptor } from "@/i18n";

import type { WebIconName } from "./icons";

export interface WebProduct {
  code: "accounting" | "tax" | "payroll" | "inventory" | "finance";
  path: string;
  icon: WebIconName;
  name: MessageDescriptor;
  line: MessageDescriptor;
}

const productMessages = defineMessages({
  accounting: {
    id: "web.products.accounting.name",
    defaultMessage: "Accounting",
    description: "Product name (mega-nav, tiles)",
  },
  accountingLine: {
    id: "web.products.accounting.line",
    defaultMessage: "Invoices with revisions, bills, bank accounts that never lock",
    description: "One-line summary of the Accounting product",
  },
  tax: { id: "web.products.tax.name", defaultMessage: "Tax", description: "Product name" },
  taxLine: {
    id: "web.products.tax.line",
    defaultMessage: "GST/HST and QST returns on the filing cycle you choose",
    description: "One-line summary of the Tax product",
  },
  payroll: {
    id: "web.products.payroll.name",
    defaultMessage: "Payroll",
    description: "Product name",
  },
  payrollLine: {
    id: "web.products.payroll.line",
    defaultMessage: "CPP, EI, QPP and QPIP, pay stubs, T4 and RL-1 slips",
    description: "One-line summary of the Payroll product",
  },
  inventory: {
    id: "web.products.inventory.name",
    defaultMessage: "Inventory",
    description: "Product name",
  },
  inventoryLine: {
    id: "web.products.inventory.line",
    defaultMessage: "Items, stock by location, costing and reorder points",
    description: "One-line summary of the Inventory product",
  },
  finance: {
    id: "web.products.finance.name",
    defaultMessage: "Finance",
    description: "Product name",
  },
  financeLine: {
    id: "web.products.finance.line",
    defaultMessage: "Loans, schedules and interest, posted to your books",
    description: "One-line summary of the Finance product",
  },
});

export const WEB_PRODUCTS: readonly WebProduct[] = [
  {
    code: "accounting",
    path: "/products/accounting",
    icon: "accounting",
    name: productMessages.accounting,
    line: productMessages.accountingLine,
  },
  {
    code: "tax",
    path: "/products/tax",
    icon: "tax",
    name: productMessages.tax,
    line: productMessages.taxLine,
  },
  {
    code: "payroll",
    path: "/products/payroll",
    icon: "payroll",
    name: productMessages.payroll,
    line: productMessages.payrollLine,
  },
  {
    code: "inventory",
    path: "/products/inventory",
    icon: "inventory",
    name: productMessages.inventory,
    line: productMessages.inventoryLine,
  },
  {
    code: "finance",
    path: "/products/finance",
    icon: "finance",
    name: productMessages.finance,
    line: productMessages.financeLine,
  },
];

export const navMessages = defineMessages({
  products: { id: "web.nav.products", defaultMessage: "Products", description: "Main nav" },
  pricing: { id: "web.nav.pricing", defaultMessage: "Pricing", description: "Main nav" },
  accountants: {
    id: "web.nav.accountants",
    defaultMessage: "For accountants",
    description: "Main nav: page for accountants and bookkeepers",
  },
  demo: { id: "web.nav.demo", defaultMessage: "Demo", description: "Main nav: instant demo" },
  resources: {
    id: "web.nav.resources",
    defaultMessage: "Resources",
    description: "Main nav: blog and guides",
  },
  signIn: { id: "web.nav.signIn", defaultMessage: "Sign in", description: "Header link" },
  startTrial: {
    id: "web.nav.startTrial",
    defaultMessage: "Start free trial",
    description: "Header primary button",
  },
  startTrialShort: {
    id: "web.nav.startTrialShort",
    defaultMessage: "Free trial",
    description: "Header primary button on phones (short)",
  },
  allProducts: {
    id: "web.nav.allProducts",
    defaultMessage: "All products",
    description: "Mega-nav link to the products overview",
  },
  includedFree: {
    id: "web.nav.includedFree",
    defaultMessage: "Included free in every package: Practice tools and the client portal.",
    description: "Mega-nav note under the products",
  },
  comparePackages: {
    id: "web.nav.comparePackages",
    defaultMessage: "Compare packages",
    description: "Mega-nav link to the pricing page",
  },
  menu: { id: "web.nav.menu", defaultMessage: "Menu", description: "Phone menu button" },
  closeMenu: {
    id: "web.nav.closeMenu",
    defaultMessage: "Close menu",
    description: "Phone menu button when open",
  },
  mainNav: {
    id: "web.nav.mainLabel",
    defaultMessage: "Main",
    description: "Accessible name of the main navigation landmark",
  },
  home: {
    id: "web.nav.home",
    defaultMessage: "home",
    description: "Screen-reader text after the logo's wordmark in the logo link ('Numo9 home')",
  },
  skip: {
    id: "web.nav.skip",
    defaultMessage: "Skip to main content",
    description: "Skip link, first focusable element",
  },
});

/** Main links after the Products menu (inside the locale tree). */
export const MAIN_LINKS = [
  { path: "/pricing", label: navMessages.pricing },
  { path: "/accountants", label: navMessages.accountants },
  { path: "/demo", label: navMessages.demo },
  { path: "/resources", label: navMessages.resources },
] as const;

export const footerMessages = defineMessages({
  label: {
    id: "web.footer.label",
    defaultMessage: "Site",
    description: "Accessible name of the footer navigation",
  },
  products: { id: "web.footer.products", defaultMessage: "Products", description: "Footer column" },
  company: { id: "web.footer.company", defaultMessage: "Numo9", description: "Footer column" },
  legal: { id: "web.footer.legal", defaultMessage: "Legal", description: "Footer column" },
  help: { id: "web.footer.help", defaultMessage: "Help", description: "Footer column" },
  about: { id: "web.footer.about", defaultMessage: "About", description: "Footer link" },
  contact: { id: "web.footer.contact", defaultMessage: "Contact", description: "Footer link" },
  status: {
    id: "web.footer.status",
    defaultMessage: "System status",
    description: "Footer link to the status page (status.<domain>)",
  },
  terms: { id: "web.footer.terms", defaultMessage: "Terms", description: "Footer legal link" },
  privacy: {
    id: "web.footer.privacy",
    defaultMessage: "Privacy",
    description: "Footer legal link (PIPEDA privacy policy)",
  },
  acceptableUse: {
    id: "web.footer.acceptableUse",
    defaultMessage: "Acceptable use",
    description: "Footer legal link",
  },
  cookies: {
    id: "web.footer.cookies",
    defaultMessage: "Cookies",
    description: "Footer legal link",
  },
  security: {
    id: "web.footer.security",
    defaultMessage: "Security",
    description: "Footer legal link",
  },
  tagline: {
    id: "web.footer.tagline",
    defaultMessage: "Numbers build a brighter tomorrow.",
    description: "Footer tagline",
  },
  copyright: {
    id: "web.footer.copyright",
    defaultMessage: "© {year} Numo9. Prices in Canadian dollars, before GST/HST.",
    description: "Footer copyright line; {year} is the current year",
  },
  noCookies: {
    id: "web.footer.noCookies",
    defaultMessage: "This site uses no tracking cookies.",
    description: "Footer note: analytics are cookie-less",
  },
});

export const LEGAL_LINKS = [
  { path: "/legal/terms", label: footerMessages.terms },
  { path: "/legal/privacy", label: footerMessages.privacy },
  { path: "/legal/acceptable-use", label: footerMessages.acceptableUse },
  { path: "/legal/cookies", label: footerMessages.cookies },
  { path: "/legal/security", label: footerMessages.security },
] as const;
