/**
 * Layout stress checks for long (pseudo-localised, French) text (X-01-T18), run in the page with
 * `page.evaluate(findLayoutProblems)`. Reported:
 * - horizontal overflow of the page (a scroll bar at the given width);
 * - an element with its own text that is cut off — wider than its box with overflow hidden /
 *   clip — unless it shows the full text another way (a `title` attribute or an `aria-label`,
 *   the design system's truncate-with-tooltip pattern).
 * Returns `[]` when the layout holds.
 */
export interface LayoutProblem {
  kind: "page-overflow" | "clipped";
  text: string;
  selector: string;
}

export function findLayoutProblems(root: Element = document.body): LayoutProblem[] {
  const problems: LayoutProblem[] = [];
  const doc = root.ownerDocument ?? document;
  const view = doc.defaultView ?? window;
  const overflow = doc.documentElement.scrollWidth - view.innerWidth;
  if (overflow > 1) {
    problems.push({ kind: "page-overflow", text: `${overflow}px`, selector: "html" });
  }
  const describe = (element: Element): string => {
    const id = element.id ? `#${element.id}` : "";
    const testId = element.getAttribute("data-testid");
    return `${element.tagName.toLowerCase()}${id}${testId ? `[data-testid=${testId}]` : ""}`;
  };
  for (const element of root.querySelectorAll<HTMLElement>("*")) {
    const ownText = [...element.childNodes]
      .filter((node) => node.nodeType === 3)
      .map((node) => node.textContent ?? "")
      .join("")
      .trim();
    if (!ownText) continue;
    const style = view.getComputedStyle(element);
    const hides = ["hidden", "clip"].includes(style.overflowX) || style.textOverflow === "ellipsis";
    if (!hides) continue;
    if (element.scrollWidth <= element.clientWidth + 1) continue;
    if (element.closest("[title], [aria-label]")) continue; // full text available on hover / AT
    problems.push({ kind: "clipped", text: ownText.slice(0, 80), selector: describe(element) });
  }
  return problems;
}
