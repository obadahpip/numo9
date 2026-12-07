"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useCallback, useEffect, useId, useRef, useState, type KeyboardEvent } from "react";

import { defineMessages, useFormatMessage } from "@/i18n";

import { WebIcon } from "../icons";
import {
  pathWithoutLocale,
  segmentOfPath,
  switchLocalePath,
  webPath,
  type WebSegment,
} from "../locale";
import { MAIN_LINKS, navMessages, WEB_PRODUCTS } from "../nav";
import { Logo } from "./Logo";

const messages = defineMessages({
  otherLanguage: {
    id: "web.nav.otherLanguage",
    defaultMessage: "{segment, select, fr {Français} other {English}}",
    description: "Locale switch link text: the name of the other language, in that language",
  },
});

const focusRing =
  "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-web-focus-on-ink";

/**
 * Website header (Q-01-T08): skip link, logo, the Products mega-nav (a disclosure: Enter / Space
 * opens, ↓ ↑ move between products, Esc closes and returns focus, Tab out or a click outside
 * closes), Pricing, For accountants, Demo, Resources, the locale switch (the same page in the
 * other language), Sign in and Start free trial. Below 1024 px: the trial button and a Menu
 * disclosure with the same links.
 */
export function SiteHeader({ segment }: { segment: WebSegment }) {
  const fm = useFormatMessage();
  const rawPathname = usePathname() ?? webPath(segment);
  // Either spelling of the address (localised or the internal route, X-03-T02) → the public one.
  const pathname =
    segmentOfPath(rawPathname) === null
      ? rawPathname
      : webPath(segment, pathWithoutLocale(rawPathname));
  const other: WebSegment = segment === "en" ? "fr" : "en";
  const [productsOpen, setProductsOpen] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);
  const productsId = useId();
  const menuId = useId();
  const trigger = useRef<HTMLButtonElement>(null);
  const panel = useRef<HTMLDivElement>(null);
  const wrapper = useRef<HTMLDivElement>(null);

  // A navigation closes the menus.
  useEffect(() => {
    setProductsOpen(false);
    setMenuOpen(false);
  }, [pathname]);

  useEffect(() => {
    if (!productsOpen) return;
    const onPointer = (event: PointerEvent) => {
      if (!wrapper.current?.contains(event.target as Node)) setProductsOpen(false);
    };
    document.addEventListener("pointerdown", onPointer);
    return () => document.removeEventListener("pointerdown", onPointer);
  }, [productsOpen]);

  const links = useCallback(
    () => Array.from(panel.current?.querySelectorAll<HTMLAnchorElement>("a[href]") ?? []),
    [],
  );

  const onTriggerKey = (event: KeyboardEvent<HTMLButtonElement>) => {
    if (event.key === "ArrowDown") {
      event.preventDefault();
      setProductsOpen(true);
      requestAnimationFrame(() => links()[0]?.focus());
    } else if (event.key === "Escape") {
      setProductsOpen(false);
    }
  };

  const onPanelKey = (event: KeyboardEvent<HTMLDivElement>) => {
    const items = links();
    const index = items.indexOf(document.activeElement as HTMLAnchorElement);
    if (event.key === "Escape") {
      event.preventDefault();
      setProductsOpen(false);
      trigger.current?.focus();
    } else if (event.key === "ArrowDown") {
      event.preventDefault();
      items[(index + 1) % items.length]?.focus();
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      items[(index - 1 + items.length) % items.length]?.focus();
    }
  };

  const onPanelBlur = (event: React.FocusEvent<HTMLDivElement>) => {
    if (!wrapper.current?.contains(event.relatedTarget as Node | null)) setProductsOpen(false);
  };

  const isCurrent = (path: string) =>
    pathname === webPath(segment, path) || pathname.startsWith(`${webPath(segment, path)}/`);

  return (
    <header className="bg-web-ink text-web-text-on-ink">
      <a
        href="#main"
        className={`sr-only focus:not-sr-only focus:absolute focus:start-4 focus:top-4 focus:z-50 focus:rounded-md focus:bg-web-sun focus:px-4 focus:py-2 focus:font-bold focus:text-web-text-on-sun ${focusRing}`}
      >
        {fm(navMessages.skip)}
      </a>
      <div className="mx-auto flex h-18 w-full max-w-web-container items-center gap-3 px-4 md:gap-6 md:px-8">
        <Link href={webPath(segment)} className={`rounded-md ${focusRing}`}>
          <Logo compact />
          <span className="sr-only">{fm(navMessages.home)}</span>
        </Link>

        <nav aria-label={fm(navMessages.mainNav)} className="hidden flex-1 lg:block">
          <ul className="flex items-center gap-1">
            <li>
              <div ref={wrapper} className="relative" onBlur={onPanelBlur}>
                <button
                  ref={trigger}
                  type="button"
                  aria-expanded={productsOpen}
                  aria-controls={productsId}
                  onClick={() => setProductsOpen((open) => !open)}
                  onKeyDown={onTriggerKey}
                  className={`inline-flex min-h-11 items-center gap-1 rounded-md px-3 text-[15px] font-medium hover:text-web-accent-on-ink ${isCurrent("/products") ? "text-web-accent-on-ink" : "text-web-text-on-ink-muted"} ${focusRing}`}
                >
                  {fm(navMessages.products)}
                  <svg
                    aria-hidden="true"
                    width="12"
                    height="12"
                    viewBox="0 0 12 12"
                    className={productsOpen ? "rotate-180" : ""}
                  >
                    <path
                      d="M2.5 4.5 6 8l3.5-3.5"
                      fill="none"
                      stroke="currentColor"
                      strokeWidth="1.5"
                      strokeLinecap="round"
                    />
                  </svg>
                </button>
                <div
                  ref={panel}
                  id={productsId}
                  hidden={!productsOpen}
                  onKeyDown={onPanelKey}
                  className="absolute start-0 top-full z-40 mt-2 w-[22rem] rounded-web-card border border-web-rule bg-web-paper p-3 text-web-text shadow-elevation-3"
                >
                  <ul>
                    {WEB_PRODUCTS.map((product) => (
                      <li key={product.code}>
                        <Link
                          href={webPath(segment, product.path)}
                          className="flex min-h-11 gap-3 rounded-lg p-3 hover:bg-web-mist focus-visible:outline-2 focus-visible:outline-web-focus"
                        >
                          <span className="inline-flex size-10 shrink-0 items-center justify-center rounded-lg bg-web-sun-soft">
                            <WebIcon name={product.icon} />
                          </span>
                          <span>
                            <span className="block font-bold">{fm(product.name)}</span>
                            <span className="block text-sm text-web-text-muted">
                              {fm(product.line)}
                            </span>
                          </span>
                        </Link>
                      </li>
                    ))}
                  </ul>
                  <div className="mt-2 border-t border-web-rule px-3 pt-3 text-sm">
                    <p className="text-web-text-muted">{fm(navMessages.includedFree)}</p>
                    <p className="mt-2 flex justify-between gap-4">
                      <Link
                        href={webPath(segment, "/products")}
                        className="font-semibold text-web-link underline-offset-2 hover:underline focus-visible:outline-2 focus-visible:outline-web-focus"
                      >
                        {fm(navMessages.allProducts)}
                      </Link>
                      <Link
                        href={webPath(segment, "/pricing")}
                        className="font-semibold text-web-link underline-offset-2 hover:underline focus-visible:outline-2 focus-visible:outline-web-focus"
                      >
                        {fm(navMessages.comparePackages)}
                      </Link>
                    </p>
                  </div>
                </div>
              </div>
            </li>
            {MAIN_LINKS.map((link) => (
              <li key={link.path}>
                <Link
                  href={webPath(segment, link.path)}
                  aria-current={isCurrent(link.path) ? "page" : undefined}
                  className={`inline-flex min-h-11 items-center rounded-md px-3 text-[15px] font-medium hover:text-web-accent-on-ink ${isCurrent(link.path) ? "text-web-accent-on-ink" : "text-web-text-on-ink-muted"} ${focusRing}`}
                >
                  {fm(link.label)}
                </Link>
              </li>
            ))}
          </ul>
        </nav>

        <div className="ms-auto flex items-center gap-2 lg:ms-0">
          <a
            href={switchLocalePath(pathname, other)}
            hrefLang={other === "fr" ? "fr-CA" : "en-CA"}
            lang={other === "fr" ? "fr-CA" : "en-CA"}
            className={`hidden min-h-11 items-center rounded-md px-2 text-sm font-semibold text-web-text-on-ink-muted hover:text-web-accent-on-ink md:inline-flex ${focusRing}`}
          >
            {fm(messages.otherLanguage, { segment: other })}
          </a>
          <Link
            href="/login"
            className={`hidden min-h-11 items-center rounded-md px-2 text-[15px] font-semibold text-web-text-on-ink hover:text-web-accent-on-ink md:inline-flex ${focusRing}`}
          >
            {fm(navMessages.signIn)}
          </Link>
          <Link
            href={webPath(segment, "/start/trial")}
            className={`inline-flex min-h-11 items-center rounded-full bg-web-sun px-3 text-sm font-bold whitespace-nowrap text-web-text-on-sun hover:bg-web-sun-hover md:px-5 md:text-[15px] ${focusRing}`}
          >
            <span className="md:hidden">{fm(navMessages.startTrialShort)}</span>
            <span className="hidden md:inline">{fm(navMessages.startTrial)}</span>
          </Link>
          <button
            type="button"
            aria-expanded={menuOpen}
            aria-controls={menuId}
            onClick={() => setMenuOpen((open) => !open)}
            className={`inline-flex min-h-11 min-w-11 items-center justify-center rounded-md border border-web-rule-on-ink text-web-text-on-ink lg:hidden ${focusRing}`}
          >
            <span className="sr-only">
              {fm(menuOpen ? navMessages.closeMenu : navMessages.menu)}
            </span>
            <svg aria-hidden="true" width="20" height="20" viewBox="0 0 20 20">
              {menuOpen ? (
                <path
                  d="M5 5l10 10M15 5 5 15"
                  stroke="currentColor"
                  strokeWidth="1.75"
                  strokeLinecap="round"
                />
              ) : (
                <path
                  d="M3 6h14M3 10h14M3 14h14"
                  stroke="currentColor"
                  strokeWidth="1.75"
                  strokeLinecap="round"
                />
              )}
            </svg>
          </button>
        </div>
      </div>

      <div id={menuId} hidden={!menuOpen} className="border-t border-web-rule-on-ink lg:hidden">
        <nav aria-label={fm(navMessages.mainNav)} className="mx-auto max-w-web-container px-5 py-4">
          <p className="text-xs font-bold tracking-wider text-web-accent-on-ink uppercase">
            {fm(navMessages.products)}
          </p>
          <ul className="mt-2 grid gap-1">
            {WEB_PRODUCTS.map((product) => (
              <li key={product.code}>
                <Link
                  href={webPath(segment, product.path)}
                  className={`flex min-h-11 items-center gap-3 rounded-md px-2 ${focusRing}`}
                >
                  <WebIcon name={product.icon} size={20} className="text-web-accent-on-ink" />
                  {fm(product.name)}
                </Link>
              </li>
            ))}
          </ul>
          <ul className="mt-4 grid gap-1 border-t border-web-rule-on-ink pt-4">
            {MAIN_LINKS.map((link) => (
              <li key={link.path}>
                <Link
                  href={webPath(segment, link.path)}
                  aria-current={isCurrent(link.path) ? "page" : undefined}
                  className={`flex min-h-11 items-center rounded-md px-2 font-medium ${focusRing}`}
                >
                  {fm(link.label)}
                </Link>
              </li>
            ))}
            <li>
              <Link
                href="/login"
                className={`flex min-h-11 items-center rounded-md px-2 font-medium ${focusRing}`}
              >
                {fm(navMessages.signIn)}
              </Link>
            </li>
            <li>
              <a
                href={switchLocalePath(pathname, other)}
                hrefLang={other === "fr" ? "fr-CA" : "en-CA"}
                lang={other === "fr" ? "fr-CA" : "en-CA"}
                className={`flex min-h-11 items-center rounded-md px-2 font-medium ${focusRing}`}
              >
                {fm(messages.otherLanguage, { segment: other })}
              </a>
            </li>
          </ul>
        </nav>
      </div>
    </header>
  );
}
