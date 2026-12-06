/** Wordmark (a proper noun, the same in every language). */
const WORDMARK = "Numo9";

/**
 * The Numo9 mark for the website (Q-01-T08): black "N9" on the yellow square + wordmark. The
 * wordmark is the visible (and accessible) text; links add their purpose in screen-reader text.
 */
export function Logo({ onInk = true }: { onInk?: boolean }) {
  return (
    <span className="inline-flex items-center gap-2">
      {/* The "N9" mark is drawn by CSS (::before), so it is not part of the link's text. */}
      <span className="inline-flex size-8 items-center justify-center rounded-md bg-web-sun text-sm font-extrabold text-web-text-on-sun before:content-['N9']" />
      <span
        className={`text-lg font-extrabold ${onInk ? "text-web-text-on-ink" : "text-web-text"}`}
      >
        {WORDMARK}
      </span>
    </span>
  );
}
