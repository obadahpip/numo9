import Link from "next/link";

import type { FormatMessage } from "@/i18n";

import { webPath, type WebSegment } from "../locale";
import { footerMessages, LEGAL_LINKS, MAIN_LINKS, navMessages, WEB_PRODUCTS } from "../nav";
import { LanguageToggle } from "./LanguageToggle";
import { Logo } from "./Logo";

/**
 * The status page (Q-04-T12, [EXTRA] E12) from `NUMO9_STATUS_URL` (e.g. `https://status.<domain>`);
 * only an https URL is linked, otherwise the link is left out.
 */
export function statusUrl(env: Record<string, string | undefined> = process.env): string | null {
  const raw = env.NUMO9_STATUS_URL?.trim();
  if (!raw) return null;
  try {
    return new URL(raw).protocol === "https:" ? raw : null;
  } catch {
    return null;
  }
}

const link =
  "rounded-sm text-web-text-on-ink-muted hover:text-web-accent-on-ink focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-web-focus-on-ink";

/**
 * Website footer (Q-01-T08): products, Numo9, legal and help columns; status link; no cookies;
 * the language toggle (X-03-T09) — the page's translated equivalent, choice remembered.
 */
export function SiteFooter({
  segment,
  fm,
  year,
  status = statusUrl(),
}: {
  segment: WebSegment;
  fm: FormatMessage;
  year: number;
  status?: string | null;
}) {
  const columns = [
    {
      title: footerMessages.products,
      links: WEB_PRODUCTS.map((p) => ({ href: webPath(segment, p.path), label: fm(p.name) })),
    },
    {
      title: footerMessages.company,
      links: [
        ...MAIN_LINKS.map((l) => ({ href: webPath(segment, l.path), label: fm(l.label) })),
        { href: webPath(segment, "/about"), label: fm(footerMessages.about) },
      ],
    },
    {
      title: footerMessages.legal,
      links: LEGAL_LINKS.map((l) => ({ href: webPath(segment, l.path), label: fm(l.label) })),
    },
    {
      title: footerMessages.help,
      links: [
        { href: webPath(segment, "/contact"), label: fm(footerMessages.contact) },
        ...(status ? [{ href: status, label: fm(footerMessages.status), external: true }] : []),
        { href: "/login", label: fm(navMessages.signIn), external: true },
      ],
    },
  ];
  return (
    <footer className="mt-auto bg-web-ink text-web-text-on-ink">
      <div className="mx-auto w-full max-w-web-container px-5 py-14 md:px-8">
        <div className="grid gap-10 md:grid-cols-[1fr_3fr]">
          <div>
            <Logo />
            <p className="mt-3 text-sm text-web-text-on-ink-muted">{fm(footerMessages.tagline)}</p>
          </div>
          <nav aria-label={fm(footerMessages.label)}>
            <ul className="grid grid-cols-2 gap-8 md:grid-cols-4">
              {columns.map((column) => (
                <li key={column.title.id}>
                  <h2 className="text-sm font-bold text-web-text-on-ink">{fm(column.title)}</h2>
                  <ul className="mt-3 grid gap-2 text-sm">
                    {column.links.map((item) => (
                      <li key={item.href}>
                        {"external" in item && item.external ? (
                          <a href={item.href} className={link}>
                            {item.label}
                          </a>
                        ) : (
                          <Link href={item.href} className={link}>
                            {item.label}
                          </Link>
                        )}
                      </li>
                    ))}
                  </ul>
                </li>
              ))}
            </ul>
          </nav>
        </div>
        <div className="mt-12 flex flex-col gap-2 border-t border-web-rule-on-ink pt-6 text-xs text-web-text-on-ink-muted md:flex-row md:justify-between">
          <p>{fm(footerMessages.copyright, { year })}</p>
          <LanguageToggle
            segment={segment}
            className={`inline-flex min-h-11 items-center font-semibold underline md:min-h-0 ${link}`}
          />
          <p>{fm(footerMessages.noCookies)}</p>
        </div>
      </div>
    </footer>
  );
}
