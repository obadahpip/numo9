"use client";

/**
 * The Create corner (F-01-T13; A-09-T06 registry; Z-03): every quick-create action the person may
 * use, each with its keyboard shortcut (`N S` — Spend money…). What the package lacks stays,
 * disabled, with the reason (U-03: never hidden). A menu button: Enter/Space/↓ open it and focus
 * the first item, ↑/↓ move (wrapping), Esc closes and returns focus to the button.
 *
 * It is one yellow sheet pinned to the corner of the screen, the easiest place to reach with a
 * mouse: closed, only the button's share of it shows; open, the same sheet unrolls into the menu,
 * the rest of the page steps back, and the plus has become the cross on the spot it was. New
 * invoice doesn't leave the page either: the menu grows into a short form (`QuickInvoice`); its
 * link still opens the full editor in a new tab, and so does `N I`.
 */
import { CloseIcon, IconSwap, LockIcon, NAV_ICONS, PlusIcon, useStage } from "@numo9/ui";
import dynamic from "next/dynamic";
import Link from "next/link";
import {
  useEffect,
  useId,
  useMemo,
  useRef,
  useState,
  type KeyboardEvent,
  type MouseEvent,
} from "react";

import { decide, useEntitlements } from "@/entitlements/store";
import { useFormatMessage } from "@/i18n";

import { myPermissions } from "./api";
import { m } from "./messages";
import { offeredQuickCreates, quickCreateUrl, shortcutOf } from "./quickCreate";

/** Loaded when it is first opened: no page pays for it. */
const QuickInvoice = dynamic(
  () => import("@/sales/invoices/QuickInvoice").then((module) => module.QuickInvoice),
  { ssr: false },
);

/** The icon of each action: the module its page belongs to. */
const ICONS: Record<string, keyof typeof NAV_ICONS> = {
  invoice: "sales",
  bill: "purchases",
  contact: "contacts",
  quote: "documents",
  "purchase-order": "purchases",
  journal: "accounting",
  spend: "banking",
  receive: "banking",
  transfer: "banking",
  "bank-account": "banking",
  loan: "finance",
  "pay-run": "payroll",
  user: "people",
};

export function CreateMenu({ org }: { org: string }) {
  const fm = useFormatMessage();
  const entitlements = useEntitlements();
  const id = useId();
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState(false);
  const [permissions, setPermissions] = useState<Set<string> | null | undefined>(undefined);
  const button = useRef<HTMLButtonElement>(null);
  const items = useRef<(HTMLElement | null)[]>([]);
  const [focus, setFocus] = useState<number | null>(null);

  // Asked once the bar is shown (not only when the menu opens): a person whose role creates
  // nothing here gets no "+" button at all.
  useEffect(() => {
    if (permissions !== undefined) return;
    myPermissions(org)
      .then(setPermissions)
      .catch(() => setPermissions(null));
  }, [org, permissions]);

  const offered = useMemo(
    () =>
      permissions === undefined
        ? []
        : offeredQuickCreates(permissions, (feature) => {
            const decision = decide(entitlements, feature);
            return decision.state === "gated"
              ? fm(m.locked, { product: decision.productName ?? decision.product ?? "" })
              : null;
          }),
    [permissions, entitlements, fm],
  );

  useEffect(() => {
    if (open && focus !== null) items.current[focus]?.focus();
  }, [open, focus, offered.length]);

  const leave = () => {
    setOpen(false);
    setForm(false);
    setFocus(null);
  };
  const close = () => {
    leave();
    button.current?.focus();
  };
  const root = useRef<HTMLDivElement>(null);
  useStage(root, open, leave);
  const startInvoice = (event: MouseEvent) => {
    // A new tab or window asked for: the full editor opens there.
    if (event.ctrlKey || event.metaKey || event.shiftKey || event.button !== 0) return leave();
    event.preventDefault();
    setForm(true);
    setFocus(null);
  };

  const onMenuKey = (event: KeyboardEvent) => {
    const count = offered.length;
    if (event.key === "Escape") {
      event.preventDefault();
      close();
    } else if (event.key === "ArrowDown" && count) {
      event.preventDefault();
      setFocus((i) => ((i ?? -1) + 1) % count);
    } else if (event.key === "ArrowUp" && count) {
      event.preventDefault();
      setFocus((i) => ((i ?? 0) - 1 + count) % count);
    } else if (event.key === "Tab") {
      setOpen(false);
    }
  };

  if (permissions !== undefined && permissions !== null && offered.length === 0) return null;

  return (
    <div
      ref={root}
      className="n9-create"
      data-create-menu=""
      data-open={open ? "true" : "false"}
      data-form={open && form ? "true" : undefined}
      onKeyDown={(event) => {
        if (form && event.key === "Escape" && !event.defaultPrevented) {
          event.preventDefault();
          close();
        }
      }}
    >
      <div className="n9-create-sheet">
        <button
          ref={button}
          type="button"
          aria-haspopup="menu"
          aria-expanded={open}
          aria-controls={`${id}-menu`}
          aria-label={fm(m.createMenu)}
          onClick={() => {
            if (open) return leave();
            setOpen(true);
            setFocus(0);
          }}
          onKeyDown={(event) => {
            if (event.key === "ArrowDown") {
              event.preventDefault();
              setOpen(true);
              setFocus(0);
            } else if (event.key === "Escape" && open) {
              event.preventDefault();
              close();
            }
          }}
          className="n9-create-button"
        >
          <IconSwap on={open} from={<PlusIcon />} to={<CloseIcon />} />
        </button>
        <span aria-hidden="true" className="n9-create-word max-md:hidden">
          {fm(m.createMenu)}
        </span>
        <h2 id={`${id}-form`} className="n9-create-title" aria-hidden={!form}>
          {fm(m.newInvoice)}
        </h2>
        {open && form ? (
          <section
            aria-labelledby={`${id}-form`}
            className="n9-create-form max-h-[100dvh] overflow-y-auto overscroll-contain px-7 pt-17 pb-5"
          >
            <QuickInvoice org={org} onDone={leave} />
          </section>
        ) : null}
        <div className="n9-create-body pt-16" hidden={!open || form}>
          <ul
            id={`${id}-menu`}
            role="menu"
            aria-label={fm(m.createMenu)}
            onKeyDown={onMenuKey}
            className="max-h-[calc(100dvh-6rem)] overflow-y-auto overscroll-contain px-3 pb-4"
          >
            {permissions === undefined ? (
              <li role="none" className="px-3 py-2 text-sm">
                {fm(m.loading)}
              </li>
            ) : null}
            {offered.map(({ entry, reason }, index) => {
              const Glyph = NAV_ICONS[ICONS[entry.id] ?? "documents"];
              const content = (
                <>
                  <span aria-hidden="true" className="inline-flex shrink-0">
                    <Glyph />
                  </span>
                  <span className="flex min-w-0 flex-col">
                    <span className="truncate font-semibold">{fm(entry.label)}</span>
                    {reason ? (
                      <span className="flex items-center gap-1 text-xs">
                        <span aria-hidden="true" className="inline-flex size-3">
                          <LockIcon />
                        </span>
                        {reason}
                      </span>
                    ) : null}
                  </span>
                  <kbd className="ms-auto shrink-0 font-sans text-xs">
                    <span className="sr-only">{fm(m.shortcut, { keys: shortcutOf(entry) })}</span>
                    <span aria-hidden="true">{shortcutOf(entry)}</span>
                  </kbd>
                </>
              );
              const className =
                "flex min-h-12 w-full items-center gap-3.5 rounded-[0.8125rem] px-3.5 py-1 text-start text-base outline-none focus:bg-[#ffe77b]";
              return (
                <li role="none" key={entry.id}>
                  {reason ? (
                    <span
                      role="menuitem"
                      aria-disabled="true"
                      tabIndex={-1}
                      ref={(el) => {
                        items.current[index] = el;
                      }}
                      className={`${className} cursor-not-allowed opacity-70`}
                      data-quick-create={entry.id}
                    >
                      {content}
                    </span>
                  ) : (
                    <Link
                      role="menuitem"
                      tabIndex={-1}
                      href={quickCreateUrl(org, entry)}
                      ref={(el) => {
                        items.current[index] = el;
                      }}
                      onClick={entry.id === "invoice" ? startInvoice : leave}
                      onPointerEnter={() => setFocus(index)}
                      className={className}
                      data-quick-create={entry.id}
                    >
                      {content}
                    </Link>
                  )}
                </li>
              );
            })}
          </ul>
        </div>
      </div>
    </div>
  );
}
