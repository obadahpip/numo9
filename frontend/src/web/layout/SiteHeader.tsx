"use client";

import { IconSwap, PRODUCT_TONES, Rosette, useGlide, useStage, type Tone } from "@numo9/ui/craft";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useCallback, useEffect, useId, useRef, useState, type KeyboardEvent } from "react";

import { useFormatMessage } from "@/i18n";

import { WebIcon } from "../icons";
import { pathWithoutLocale, segmentOfPath, webPath, type WebSegment } from "../locale";
import { MAIN_LINKS, navMessages, WEB_PRODUCTS } from "../nav";
import { LanguageToggle } from "./LanguageToggle";
import { Logo } from "./Logo";

/** Between a name and its line, for screen readers: on screen they are two lines. */
const SPACE = " ";

const PRODUCTS = "/products";

/** The tone of a website page: a product page wears its product's, every other page the brand's. */
export function toneOfPath(path: string): Tone {
  const product = WEB_PRODUCTS.find((p) => p.path === path);
  return (product && PRODUCT_TONES[product.code]) ?? "sun";
}

/**
 * Website header (Q-01-T08, Z-03): skip link, logo, the Products mega-nav (a disclosure: Enter /
 * Space opens, the arrows move between products, Esc closes and returns focus, Tab out or a click
 * outside closes), Pricing, For accountants, Demo, Resources, the language toggle (the translated
 * equivalent of the page, X-03-T09), Sign in and Start free trial. Below 1280 px: the trial button
 * and a Menu disclosure with the same links.
 *
 * It stays at the top in the page's tone. One pill glides under the link you point at and rests on
 * the current page; the products unroll from the header's edge while the page steps back.
 */
export function SiteHeader({ segment }: { segment: WebSegment }) {
  const fm = useFormatMessage();
  const rawPathname = usePathname() ?? webPath(segment);
  const internal = pathWithoutLocale(rawPathname);
  // Either spelling of the address (localised or the internal route, X-03-T02) → the public one.
  const pathname = segmentOfPath(rawPathname) === null ? rawPathname : webPath(segment, internal);
  const [productsOpen, setProductsOpen] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);
  const [pointed, setPointed] = useState<string | null>(null);
  const productsId = useId();
  const menuId = useId();
  const trigger = useRef<HTMLButtonElement>(null);
  const menuButton = useRef<HTMLButtonElement>(null);
  const panel = useRef<HTMLDivElement>(null);
  const wrapper = useRef<HTMLDivElement>(null);

  const isCurrent = (path: string) =>
    pathname === webPath(segment, path) || pathname.startsWith(`${webPath(segment, path)}/`);
  const current = [PRODUCTS, ...MAIN_LINKS.map((link) => link.path)].find(isCurrent) ?? null;
  const marked = productsOpen ? PRODUCTS : (pointed ?? current);
  // The pill is placed in the header itself, so the products panel can span its whole width.
  const { list: header, pill } = useGlide<HTMLElement>({ watch: marked });
  useStage(header, productsOpen || menuOpen, () => {
    setProductsOpen(false);
    setMenuOpen(false);
  });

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
    } else if (event.key === "ArrowDown" || event.key === "ArrowRight") {
      event.preventDefault();
      items[(index + 1) % items.length]?.focus();
    } else if (event.key === "ArrowUp" || event.key === "ArrowLeft") {
      event.preventDefault();
      items[(index - 1 + items.length) % items.length]?.focus();
    }
  };

  const onPanelBlur = (event: React.FocusEvent<HTMLDivElement>) => {
    // Nothing focused next (a click on plain text in the panel) is not leaving it.
    if (event.relatedTarget && !wrapper.current?.contains(event.relatedTarget as Node))
      setProductsOpen(false);
  };

  const onMenuKey = (event: KeyboardEvent<HTMLElement>) => {
    if (event.key !== "Escape" || !menuOpen) return;
    setMenuOpen(false);
    menuButton.current?.focus();
  };

  const point = (path: string) => ({
    onPointerEnter: () => setPointed(path),
    onFocus: () => setPointed(path),
  });
  const glide = (path: string) => (marked === path ? "on" : undefined);

  return (
    <header
      ref={header}
      data-tone={toneOfPath(internal)}
      className="n9-site-header text-web-text"
      onKeyDown={onMenuKey}
    >
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:absolute focus:start-4 focus:top-4 focus:z-50 focus:rounded-md focus:bg-web-sun focus:px-4 focus:py-2 focus:font-bold focus:text-web-text-on-sun"
      >
        {fm(navMessages.skip)}
      </a>
      <span ref={pill} aria-hidden="true" className="n9-glide rounded-md bg-tone-note" />
      <div className="n9-site-in static">
        <div className="n9-site-bar">
          <Link href={webPath(segment)} className="inline-flex shrink-0 items-center rounded-md">
            <Logo compact />
            <span className="sr-only">{fm(navMessages.home)}</span>
          </Link>

          <nav
            aria-label={fm(navMessages.mainNav)}
            className="hidden min-[1280px]:block"
            onPointerLeave={() => setPointed(null)}
            onBlur={(event) => {
              if (!event.currentTarget.contains(event.relatedTarget as Node | null))
                setPointed(null);
            }}
          >
            <ul className="flex h-full items-stretch">
              <li>
                <div ref={wrapper} className="h-full" onBlur={onPanelBlur}>
                  <button
                    ref={trigger}
                    type="button"
                    aria-expanded={productsOpen}
                    aria-controls={productsId}
                    onClick={() => setProductsOpen((open) => !open)}
                    onKeyDown={onTriggerKey}
                    className="n9-site-link rounded-md"
                    {...point(PRODUCTS)}
                  >
                    <span data-glide={glide(PRODUCTS)}>
                      {fm(navMessages.products)}
                      <svg
                        aria-hidden="true"
                        width="12"
                        height="12"
                        viewBox="0 0 12 12"
                        className={`transition-transform duration-300 ${productsOpen ? "rotate-180" : ""}`}
                      >
                        <path
                          d="M2.5 4.5 6 8l3.5-3.5"
                          fill="none"
                          stroke="currentColor"
                          strokeWidth="1.75"
                          strokeLinecap="round"
                          strokeLinejoin="round"
                        />
                      </svg>
                    </span>
                  </button>
                  <div
                    ref={panel}
                    id={productsId}
                    hidden={!productsOpen}
                    onKeyDown={onPanelKey}
                    className="n9-unroll absolute inset-x-0 top-full bg-tone-wash pb-8"
                  >
                    <div className="n9-site-in">
                      <ul className="grid grid-cols-5 gap-3">
                        {WEB_PRODUCTS.map((product) => (
                          <li key={product.code} className="flex">
                            <Link
                              href={webPath(segment, product.path)}
                              data-tone={PRODUCT_TONES[product.code]}
                              className="n9-note-link min-h-52 flex-1 p-5"
                            >
                              <Rosette />
                              <WebIcon name={product.icon} size={28} className="relative" />
                              <span className="figure relative mt-3 text-xl">
                                {fm(product.name)}
                              </span>
                              {SPACE}
                              <span className="relative mt-1.5 text-[0.9375rem] leading-snug">
                                {fm(product.line)}
                              </span>
                            </Link>
                          </li>
                        ))}
                      </ul>
                      <div className="mt-5 flex flex-wrap items-center justify-between gap-x-8 gap-y-2">
                        <p className="text-web-text-muted">{fm(navMessages.includedFree)}</p>
                        <p className="flex gap-6">
                          <Link
                            href={webPath(segment, PRODUCTS)}
                            className="inline-flex min-h-11 items-center font-semibold underline"
                          >
                            {fm(navMessages.allProducts)}
                          </Link>
                          <Link
                            href={webPath(segment, "/pricing")}
                            className="inline-flex min-h-11 items-center font-semibold underline"
                          >
                            {fm(navMessages.comparePackages)}
                          </Link>
                        </p>
                      </div>
                    </div>
                  </div>
                </div>
              </li>
              {MAIN_LINKS.map((link) => (
                <li key={link.path}>
                  <Link
                    href={webPath(segment, link.path)}
                    aria-current={isCurrent(link.path) ? "page" : undefined}
                    className="n9-site-link rounded-md"
                    {...point(link.path)}
                  >
                    <span data-glide={glide(link.path)}>{fm(link.label)}</span>
                  </Link>
                </li>
              ))}
            </ul>
          </nav>

          <div className="ms-auto flex items-stretch gap-1">
            <LanguageToggle
              segment={segment}
              className="n9-site-link hidden rounded-md px-3 underline-offset-4 hover:underline md:inline-flex"
            />
            <Link
              href="/login"
              className="n9-site-link me-3 hidden rounded-md px-3 underline-offset-4 hover:underline md:inline-flex min-[1280px]:me-1 xl:me-3"
            >
              {fm(navMessages.signIn)}
            </Link>
            <Link
              href={webPath(segment, "/start/trial")}
              className="n9-press inline-flex min-h-12 items-center self-center rounded-[14px] bg-web-ink px-4 font-semibold whitespace-nowrap text-web-text-on-ink hover:bg-web-ink-hover md:px-6 min-[1280px]:px-4 xl:px-6"
            >
              {/* The short words again between 1280 and 1440 px, where the whole menu has to fit. */}
              <span className="md:hidden min-[1280px]:inline xl:hidden">
                {fm(navMessages.startTrialShort)}
              </span>
              <span className="hidden md:inline min-[1280px]:hidden xl:inline">
                {fm(navMessages.startTrial)}
              </span>
            </Link>
            <button
              ref={menuButton}
              type="button"
              aria-expanded={menuOpen}
              aria-controls={menuId}
              onClick={() => setMenuOpen((open) => !open)}
              className="n9-press inline-flex size-12 items-center justify-center self-center rounded-[14px] hover:bg-tone-note aria-expanded:bg-tone-note min-[1280px]:hidden"
            >
              <span className="sr-only">
                {fm(menuOpen ? navMessages.closeMenu : navMessages.menu)}
              </span>
              <IconSwap
                on={menuOpen}
                from={
                  <svg width="26" height="26" viewBox="0 0 24 24">
                    <path
                      d="M4 7h16M4 12h16M4 17h16"
                      stroke="currentColor"
                      strokeWidth="2"
                      strokeLinecap="round"
                    />
                  </svg>
                }
                to={
                  <svg width="26" height="26" viewBox="0 0 24 24">
                    <path
                      d="M6 6l12 12M18 6L6 18"
                      stroke="currentColor"
                      strokeWidth="2"
                      strokeLinecap="round"
                    />
                  </svg>
                }
              />
            </button>
          </div>
        </div>
      </div>

      <div
        id={menuId}
        hidden={!menuOpen}
        className="n9-unroll absolute inset-x-0 top-full max-h-[calc(100dvh-var(--n9-site-header))] overflow-y-auto bg-tone-wash min-[1280px]:hidden"
      >
        <nav aria-label={fm(navMessages.mainNav)} className="n9-site-in pt-2 pb-8">
          <p className="font-semibold">{fm(navMessages.products)}</p>
          <ul className="mt-2 grid gap-2 sm:grid-cols-2">
            {WEB_PRODUCTS.map((product) => (
              <li key={product.code} className="flex">
                <Link
                  href={webPath(segment, product.path)}
                  data-tone={PRODUCT_TONES[product.code]}
                  className="n9-note-link min-h-15 flex-1 flex-row! items-center gap-3.5 px-4"
                >
                  <WebIcon name={product.icon} />
                  <span className="figure text-lg">{fm(product.name)}</span>
                </Link>
              </li>
            ))}
          </ul>
          <ul className="mt-5">
            {MAIN_LINKS.map((link) => (
              <li key={link.path} className="border-t border-web-wash-rule">
                <Link
                  href={webPath(segment, link.path)}
                  aria-current={isCurrent(link.path) ? "page" : undefined}
                  className="flex min-h-14 items-center rounded-md text-lg font-semibold"
                >
                  {fm(link.label)}
                </Link>
              </li>
            ))}
            <li className="border-t border-web-wash-rule md:hidden">
              <Link
                href="/login"
                className="flex min-h-14 items-center rounded-md text-lg font-semibold"
              >
                {fm(navMessages.signIn)}
              </Link>
            </li>
            <li className="border-t border-web-wash-rule md:hidden">
              <LanguageToggle
                segment={segment}
                className="flex min-h-14 items-center rounded-md text-lg font-semibold"
              />
            </li>
          </ul>
        </nav>
      </div>
    </header>
  );
}
