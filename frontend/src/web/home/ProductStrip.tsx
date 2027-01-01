import { PRODUCT_TONES } from "@numo9/ui/server-safe";

import type { FormatMessage } from "@/i18n";

import { WebIcon } from "../icons";
import { webPath, WEB_LOCALES, type WebSegment } from "../locale";
import { WEB_PRODUCTS } from "../nav";
import { ProductPaper } from "../samples/Papers";
import { homeMessages as m } from "./messages";
import { OpenStrip } from "./OpenStrip";

/**
 * Five products, five notes: the one you reach for grows and shows its paper (Z-03). The notes are
 * made on the server; the browser only learns which one is open.
 */
export function ProductStrip({
  segment,
  labelledBy,
  fm,
}: {
  segment: WebSegment;
  labelledBy: string;
  fm: FormatMessage;
}) {
  return (
    <OpenStrip
      labelledBy={labelledBy}
      notes={WEB_PRODUCTS.map((product) => ({
        key: product.code,
        tone: PRODUCT_TONES[product.code] ?? "sun",
        icon: <WebIcon name={product.icon} size={32} />,
        title: fm(product.name),
        href: webPath(segment, product.path),
        face: (
          <>
            <p>{fm(product.line)}</p>
            <span aria-hidden="true" className="n9-note-more">
              {fm(m.explore, { product: fm(product.name) })}
            </span>
          </>
        ),
        paper: <ProductPaper code={product.code} fm={fm} locale={WEB_LOCALES[segment]} />,
      }))}
    />
  );
}
