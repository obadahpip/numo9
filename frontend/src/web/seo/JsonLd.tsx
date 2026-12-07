import { serializeJsonLd } from "./jsonld";

/**
 * Structured data block (Q-04-T07). A data block is not executed by the browser, so the Content
 * Security Policy's script rules do not apply to it; its text is escaped by `serializeJsonLd`.
 */
export function JsonLd({ data }: { data: object | object[] }) {
  return (
    <script
      type="application/ld+json"
      // JSON escaped for HTML by serializeJsonLd
      dangerouslySetInnerHTML={{ __html: serializeJsonLd(data) }}
    />
  );
}
