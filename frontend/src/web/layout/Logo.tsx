/** Wordmark (a proper noun, the same in every language). */
const WORDMARK = "Numo9";

/**
 * The Numo9 mark for the website (Q-01-T08): black "N9" on the yellow square + wordmark. The
 * wordmark is the visible (and accessible) text; links add their purpose in screen-reader text.
 * `compact` (header): below 768 px only the mark shows and the wordmark stays for screen readers,
 * so long translations of the header buttons still fit at 360 px (Q-01-T24).
 */
export function Logo({ compact = false }: { compact?: boolean }) {
  return (
    <span className="inline-flex items-center gap-2.5">
      {/* The "N9" mark is drawn by CSS (::before), so it is not part of the link's text. */}
      <span className="figure inline-flex size-9.5 items-center justify-center rounded-[9px] bg-web-sun text-base text-web-text-on-sun before:content-['N9']" />
      <span className={`figure text-[1.4375rem] text-web-text ${compact ? "max-md:sr-only" : ""}`}>
        {WORDMARK}
      </span>
    </span>
  );
}
