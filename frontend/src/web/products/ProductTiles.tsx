import { PRODUCT_TONES, Rosette } from "@numo9/ui/server-safe";
import Link from "next/link";

import type { FormatMessage } from "@/i18n";

import { WebIcon } from "../icons";
import { webPath, type WebSegment } from "../locale";
import { WEB_PRODUCTS, type WebProduct } from "../nav";

import { productMessages as m } from "./messages";

/** Product notes (icon, name, one line, "Explore …") linking to the product pages. */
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
    <ul className={`mt-10 grid gap-4 ${className}`}>
      {WEB_PRODUCTS.filter((p) => p.code !== except).map((product) => (
        <li key={product.code} className="flex">
          <Link
            href={webPath(segment, product.path)}
            data-tone={PRODUCT_TONES[product.code]}
            className="n9-note-link min-h-76 flex-1 p-6"
          >
            <Rosette />
            <WebIcon name={product.icon} size={32} className="relative" />
            <span className="figure relative mt-4 text-2xl">{fm(product.name)}</span>
            <span className="relative mt-2 mb-6 text-[1.0625rem] leading-snug">
              {fm(product.line)}
            </span>
            <span className="n9-note-more relative mt-auto">
              {fm(m.explore, { product: fm(product.name) })}
            </span>
          </Link>
        </li>
      ))}
    </ul>
  );
}
