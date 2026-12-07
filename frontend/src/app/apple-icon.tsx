import { ImageResponse } from "next/og";

/** Apple touch icon (Q-01-T21) from the Numo9 mark: black N9 on the brand yellow, 180 × 180. */
export const size = { width: 180, height: 180 };
const MARK = "N9";
export const contentType = "image/png";

export default function AppleIcon() {
  return new ImageResponse(
    <div
      style={{
        width: "100%",
        height: "100%",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        background: "#FFD100",
        color: "#111111",
        fontSize: 84,
        fontWeight: 800,
        fontFamily: "sans-serif",
      }}
    >
      {MARK}
    </div>,
    size,
  );
}
