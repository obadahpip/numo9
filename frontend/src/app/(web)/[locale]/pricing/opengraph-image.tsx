import { isWebSegment } from "@/web/locale";
import { OG_CONTENT_TYPE, OG_SIZE, ogImage } from "@/web/og/OgImage";
import { ogTexts } from "@/web/og/text";

/** Share image of the pricing page (Q-01-T21), in the page's language. */
export const size = OG_SIZE;
export const contentType = OG_CONTENT_TYPE;
export const alt = "Numo9";

export default async function Image({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  const [eyebrow, title, footer] = await ogTexts(isWebSegment(locale) ? locale : "en", [
    "web.pricing.eyebrow",
    "web.pricing.title",
    "web.footer.tagline",
  ]);
  return ogImage({ eyebrow: eyebrow ?? "", title: title ?? "", footer: footer ?? "" });
}
