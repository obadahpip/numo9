import Link from "next/link";

import type { FormatMessage } from "@/i18n";

import { WebIcon } from "../icons";
import { webPath, type WebSegment } from "../locale";
import { WEB_PRODUCTS, type WebProduct } from "../nav";

import { productMessages as m } from "./messages";

/** Product tiles (icon well, name, one line, "Explore …") linking to the product pages. */
export function ProductTiles({
  segment,
  fm,
  except,
  className = "md:grid-cols-2 lg:grid-cols-5",
}: {
  segment: WebSegment;
  fm: FormatMessage;
  except?: WebProduct["code"];
  className?: string;
}) {
  return (
    <ul className={`mt-10 grid gap-5 ${className}`}>
      {WEB_PRODUCTS.filter((p) => p.code !== except).map((product) => (
        <li key={product.code}>
          <Link
            href={webPath(segment, product.path)}
            className="group flex h-full flex-col rounded-web-card border border-web-rule bg-web-paper p-6 hover:border-web-text focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-web-focus"
          >
            <span className="inline-flex size-12 items-center justify-center rounded-xl bg-web-sun-soft">
              <WebIcon name={product.icon} />
            </span>
            <span className="mt-5 text-xl font-bold">{fm(product.name)}</span>
            <span className="mt-2 text-sm text-web-text-muted">{fm(product.line)}</span>
            <span className="mt-auto pt-5 text-sm font-semibold text-web-link group-hover:underline">
              {fm(m.explore, { product: fm(product.name) })}
            </span>
          </Link>
        </li>
      ))}
    </ul>
  );
}
