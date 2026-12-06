import { ImageResponse } from "next/og";

/** Open Graph image size (Q-01-T21): 1200 × 630, the size every network accepts. */
export const OG_SIZE = { width: 1200, height: 630 };
export const OG_CONTENT_TYPE = "image/png";

const INK = "#111111";
const SUN = "#FFD100";
const MUTED = "#D0D5DD";
const RAISED = "#2B3038";
/** Brand mark and wordmark (proper nouns, the same in every language). */
const MARK = "N9";
const WORDMARK = "Numo9";

/**
 * Original Numo9 share image (Q-01-T21, "ledger lines" direction of Q-01-T02): ink background,
 * the N9 mark, an eyebrow, the page's title and the ledger columns with the one yellow column.
 * Rendered by Next.js's ImageResponse (satori), self-hosted — no third-party image service.
 */
export function ogImage({
  eyebrow,
  title,
  footer,
}: {
  eyebrow: string;
  title: string;
  footer: string;
}) {
  const bars = [90, 140, 120, 200, 170, 260];
  return new ImageResponse(
    <div
      style={{
        width: "100%",
        height: "100%",
        display: "flex",
        background: INK,
        color: "#FFFFFF",
        padding: "64px 72px",
        fontFamily: "sans-serif",
      }}
    >
      <div
        style={{
          display: "flex",
          flexDirection: "column",
          flex: 1,
          justifyContent: "space-between",
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: 18 }}>
          <div
            style={{
              width: 64,
              height: 64,
              borderRadius: 14,
              background: SUN,
              color: INK,
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              fontSize: 30,
              fontWeight: 800,
            }}
          >
            {MARK}
          </div>
          <div style={{ fontSize: 38, fontWeight: 800 }}>{WORDMARK}</div>
        </div>
        <div style={{ display: "flex", flexDirection: "column", maxWidth: 700 }}>
          <div
            style={{
              fontSize: 24,
              fontWeight: 700,
              color: SUN,
              letterSpacing: 2,
              textTransform: "uppercase",
            }}
          >
            {eyebrow}
          </div>
          <div style={{ fontSize: 60, fontWeight: 800, lineHeight: 1.08, marginTop: 18 }}>
            {title}
          </div>
        </div>
        <div style={{ fontSize: 24, color: MUTED }}>{footer}</div>
      </div>
      <div
        style={{ display: "flex", alignItems: "flex-end", gap: 18, width: 330, paddingBottom: 8 }}
      >
        {bars.map((height, i) => (
          <div key={i} style={{ width: 36, height, background: RAISED, borderRadius: 8 }} />
        ))}
        <div style={{ width: 36, height: 340, background: SUN, borderRadius: 8 }} />
      </div>
    </div>,
    OG_SIZE,
  );
}
