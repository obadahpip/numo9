import type { SVGProps } from "react";

/** Inline 24 px stroke icons used by the shell. Decorative: the control carries the label. */
function Icon(props: SVGProps<SVGSVGElement>) {
  return (
    <svg
      width="20"
      height="20"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
      {...props}
    />
  );
}

/** Padlock: a navigation item whose module isn't in the organisation's package (U-03-T11). */
export function LockIcon() {
  return (
    <Icon width="14" height="14" data-icon="lock">
      <rect x="5" y="11" width="14" height="10" rx="2" />
      <path d="M8 11V7a4 4 0 0 1 8 0v4" />
    </Icon>
  );
}

/** Plus: the top bar's create menu (F-01-T13). */
export function PlusIcon() {
  return (
    <Icon data-icon="plus">
      <path d="M12 5v14M5 12h14" />
    </Icon>
  );
}

export function MenuIcon() {
  return (
    <Icon>
      <path d="M4 6h16M4 12h16M4 18h16" />
    </Icon>
  );
}

export function CloseIcon() {
  return (
    <Icon>
      <path d="M6 6l12 12M18 6L6 18" />
    </Icon>
  );
}

export function BellIcon() {
  return (
    <Icon>
      <path d="M6 8a6 6 0 1 1 12 0c0 7 3 9 3 9H3s3-2 3-9" />
      <path d="M10.3 21a1.94 1.94 0 0 0 3.4 0" />
    </Icon>
  );
}

export function UserIcon() {
  return (
    <Icon>
      <circle cx="12" cy="8" r="4" />
      <path d="M4 21a8 8 0 0 1 16 0" />
    </Icon>
  );
}

export function ChevronIcon() {
  return (
    <Icon width="16" height="16">
      <path d="M9 6l6 6-6 6" />
    </Icon>
  );
}

export function ChevronDownIcon() {
  return (
    <Icon width="16" height="16">
      <path d="M6 9l6 6 6-6" />
    </Icon>
  );
}

export function SearchIcon() {
  return (
    <Icon width="16" height="16">
      <circle cx="11" cy="11" r="7" />
      <path d="M20 20l-3.5-3.5" />
    </Icon>
  );
}

/** Back (points to the start edge; mirrored in RTL). */
export function ArrowBackIcon() {
  return (
    <Icon data-icon="back" className="rtl:-scale-x-100">
      <path d="M19 12H5M11 6l-6 6 6 6" />
    </Icon>
  );
}

export function FilterIcon() {
  return (
    <Icon data-icon="filter">
      <path d="M4 7h16M7 12h10M10 17h4" />
    </Icon>
  );
}

export function SendIcon() {
  return (
    <Icon data-icon="send">
      <path d="M3 11.5L21 4l-6.5 17-3.2-7.3z" />
    </Icon>
  );
}

/* --- Z-02-T02: sidebar module icons (20 px, decorative; the link or button carries the name) --- */

export function HomeIcon() {
  return (
    <Icon data-icon="home">
      <path d="M4 11l8-7 8 7" />
      <path d="M6 9.5V20h12V9.5" />
      <path d="M10 20v-5h4v5" />
    </Icon>
  );
}

export function ReceiptIcon() {
  return (
    <Icon data-icon="receipt">
      <path d="M6 3h12v18l-3-2-3 2-3-2-3 2z" />
      <path d="M9 8h6M9 12h6M9 16h3" />
    </Icon>
  );
}

export function CartIcon() {
  return (
    <Icon data-icon="cart">
      <path d="M3 4h2l2.4 11h10.2L20 7H6.2" />
      <circle cx="9" cy="19" r="1.5" />
      <circle cx="17" cy="19" r="1.5" />
    </Icon>
  );
}

export function BankIcon() {
  return (
    <Icon data-icon="bank">
      <path d="M3 9l9-5 9 5" />
      <path d="M5 10v7M9.5 10v7M14.5 10v7M19 10v7" />
      <path d="M3 20h18" />
    </Icon>
  );
}

export function ContactsIcon() {
  return (
    <Icon data-icon="contacts">
      <circle cx="9" cy="8" r="3.5" />
      <path d="M2.5 20a6.5 6.5 0 0 1 13 0" />
      <path d="M16 4.5a3.5 3.5 0 0 1 0 7M18 14.5a6.5 6.5 0 0 1 3.5 5.5" />
    </Icon>
  );
}

export function LedgerIcon() {
  return (
    <Icon data-icon="ledger">
      <path d="M5 4h11a3 3 0 0 1 3 3v13H8a3 3 0 0 1-3-3z" />
      <path d="M5 17a3 3 0 0 1 3-3h11" />
      <path d="M9 8h6" />
    </Icon>
  );
}

export function TaxIcon() {
  return (
    <Icon data-icon="tax">
      <rect x="4" y="3" width="16" height="18" rx="2" />
      <path d="M9 15l6-6" />
      <circle cx="9.5" cy="9.5" r="1" />
      <circle cx="14.5" cy="14.5" r="1" />
    </Icon>
  );
}

export function BoxIcon() {
  return (
    <Icon data-icon="box">
      <path d="M3 7.5L12 3l9 4.5v9L12 21l-9-4.5z" />
      <path d="M3 7.5l9 4.5 9-4.5M12 12v9" />
    </Icon>
  );
}

export function WalletIcon() {
  return (
    <Icon data-icon="wallet">
      <rect x="3" y="6" width="18" height="14" rx="2" />
      <path d="M3 10h18M16 15h2" />
      <path d="M6 6l9-3 1 3" />
    </Icon>
  );
}

export function PeopleIcon() {
  return (
    <Icon data-icon="people">
      <circle cx="12" cy="7" r="3.5" />
      <path d="M5 21v-1a7 7 0 0 1 14 0v1" />
    </Icon>
  );
}

export function BadgeIcon() {
  return (
    <Icon data-icon="badge">
      <rect x="4" y="4" width="16" height="17" rx="2" />
      <circle cx="12" cy="11" r="2.5" />
      <path d="M8 17.5a4 4 0 0 1 8 0M10 4V2.5h4V4" />
    </Icon>
  );
}

export function KanbanIcon() {
  return (
    <Icon data-icon="kanban">
      <rect x="3" y="4" width="18" height="16" rx="2" />
      <path d="M9 4v16M15 4v16" />
      <path d="M5.5 8h1.5M11 8h2M17 8h1.5M11 12h2" />
    </Icon>
  );
}

export function CoinsIcon() {
  return (
    <Icon data-icon="coins">
      <ellipse cx="9" cy="7" rx="6" ry="3" />
      <path d="M3 7v5c0 1.7 2.7 3 6 3s6-1.3 6-3V7" />
      <path d="M15 10.2c3.3.3 6 1.5 6 2.8v4c0 1.7-2.7 3-6 3-2.2 0-4.1-.6-5.2-1.4" />
    </Icon>
  );
}

export function ChartIcon() {
  return (
    <Icon data-icon="chart">
      <path d="M4 4v16h16" />
      <path d="M8 16v-4M12 16V8M16 16v-6" />
    </Icon>
  );
}

export function FileIcon() {
  return (
    <Icon data-icon="file">
      <path d="M6 3h8l4 4v14H6z" />
      <path d="M14 3v4h4M9 13h6M9 17h6" />
    </Icon>
  );
}

export function GearIcon() {
  return (
    <Icon data-icon="gear">
      <circle cx="12" cy="12" r="3" />
      <path d="M12 2.5v3M12 18.5v3M2.5 12h3M18.5 12h3M5.3 5.3l2.1 2.1M16.6 16.6l2.1 2.1M5.3 18.7l2.1-2.1M16.6 7.4l2.1-2.1" />
    </Icon>
  );
}

export function BriefcaseIcon() {
  return (
    <Icon data-icon="briefcase">
      <rect x="3" y="7" width="18" height="13" rx="2" />
      <path d="M9 7V4.5h6V7M3 12.5h18" />
    </Icon>
  );
}

export function StarIcon({ filled = false }: { filled?: boolean }) {
  return (
    <Icon width="18" height="18" data-icon="star" fill={filled ? "currentColor" : "none"}>
      <path d="M12 3.5l2.6 5.4 5.9.8-4.3 4.1 1 5.9L12 16.9l-5.2 2.8 1-5.9-4.3-4.1 5.9-.8z" />
    </Icon>
  );
}

export function ClockIcon() {
  return (
    <Icon data-icon="clock">
      <circle cx="12" cy="12" r="8.5" />
      <path d="M12 7.5V12l3 2" />
    </Icon>
  );
}

export function HelpIcon() {
  return (
    <Icon data-icon="help">
      <circle cx="12" cy="12" r="9" />
      <path d="M9.4 9.5a2.7 2.7 0 0 1 5.3.7c0 1.8-2.7 2.2-2.7 3.9" />
      <path d="M12 17h.01" />
    </Icon>
  );
}

/** Sidebar collapse / expand (points toward the edge the sidebar folds into; mirrored in RTL). */
export function PanelIcon() {
  return (
    <Icon width="18" height="18" data-icon="panel" className="rtl:-scale-x-100">
      <rect x="3" y="4" width="18" height="16" rx="2" />
      <path d="M9 4v16M15 10l-2 2 2 2" />
    </Icon>
  );
}

export function CheckIcon() {
  return (
    <Icon width="16" height="16" data-icon="check">
      <path d="M5 12.5l4.5 4.5L19 7.5" />
    </Icon>
  );
}

/** Sidebar section icons by id, so the app passes a plain string (`icon: "sales"`). */
export const NAV_ICONS = {
  home: HomeIcon,
  sales: ReceiptIcon,
  purchases: CartIcon,
  banking: BankIcon,
  contacts: ContactsIcon,
  accounting: LedgerIcon,
  tax: TaxIcon,
  inventory: BoxIcon,
  payroll: WalletIcon,
  people: PeopleIcon,
  me: BadgeIcon,
  projects: KanbanIcon,
  finance: CoinsIcon,
  reports: ChartIcon,
  documents: FileIcon,
  settings: GearIcon,
  practice: BriefcaseIcon,
  favourites: () => <StarIcon />,
  recent: ClockIcon,
} as const;

export type NavIconName = keyof typeof NAV_ICONS;
