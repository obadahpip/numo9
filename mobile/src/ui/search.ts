/**
 * Forgiving search for pickers (Y-01-T07): accents and case ignored ("Quebec" finds "Québec",
 * "cheque" finds "Chèque"), and one typo per word of 4+ letters (two for 8+) is tolerated
 * ("insurnace" finds "Insurance"). Ranked: starts with > contains > close match.
 */
export function normalizeSearch(text: string): string {
  return text
    .normalize("NFD")
    .replace(/[̀-ͯ]/g, "")
    .replace(/[’'`]/g, "'")
    .toLowerCase()
    .replace(/\s+/g, " ")
    .trim();
}

/** Optimal string alignment distance (Damerau–Levenshtein with adjacent swaps), capped. */
export function editDistance(a: string, b: string, max = 2): number {
  if (Math.abs(a.length - b.length) > max) return max + 1;
  const rows = a.length + 1;
  const cols = b.length + 1;
  const d: number[][] = Array.from({ length: rows }, (_, i) =>
    Array.from({ length: cols }, (_, j) => (i === 0 ? j : j === 0 ? i : 0)),
  );
  for (let i = 1; i < rows; i += 1) {
    let rowMin = Infinity;
    for (let j = 1; j < cols; j += 1) {
      const cost = a[i - 1] === b[j - 1] ? 0 : 1;
      let value = Math.min(d[i - 1]![j]! + 1, d[i]![j - 1]! + 1, d[i - 1]![j - 1]! + cost);
      if (i > 1 && j > 1 && a[i - 1] === b[j - 2] && a[i - 2] === b[j - 1]) {
        value = Math.min(value, d[i - 2]![j - 2]! + 1);
      }
      d[i]![j] = value;
      rowMin = Math.min(rowMin, value);
    }
    if (rowMin > max) return max + 1;
  }
  return d[a.length]![b.length]!;
}

const allowedTypos = (word: string) => (word.length >= 8 ? 2 : word.length >= 4 ? 1 : 0);

/** 3 = starts with, 2 = word starts with, 1 = contains / close match per word, 0 = no match. */
export function matchScore(haystack: string, query: string): number {
  const text = normalizeSearch(haystack);
  const q = normalizeSearch(query);
  if (!q) return 1;
  if (text.startsWith(q)) return 3;
  const words = text.split(/[\s\-/,.()]+/).filter(Boolean);
  if (words.some((w) => w.startsWith(q))) return 2;
  if (text.includes(q)) return 1.5;
  // Every query word must match some word (prefix, or within the typo budget).
  const ok = q.split(" ").every((part) =>
    words.some((word) => {
      if (word.startsWith(part)) return true;
      const budget = allowedTypos(part);
      if (!budget) return false;
      const candidate = word.slice(
        0,
        Math.max(part.length, Math.min(word.length, part.length + budget)),
      );
      return (
        editDistance(part, candidate, budget) <= budget ||
        editDistance(part, word, budget) <= budget
      );
    }),
  );
  return ok ? 1 : 0;
}

export interface Searchable {
  label: string;
  description?: string;
  keywords?: readonly string[];
}

/** Matching items, best first (stable for equal scores). */
export function searchItems<T extends Searchable>(items: readonly T[], query: string): T[] {
  if (!normalizeSearch(query)) return [...items];
  return items
    .map((item, index) => {
      const fields = [item.label, item.description ?? "", ...(item.keywords ?? [])];
      const score = Math.max(...fields.map((f) => (f ? matchScore(f, query) : 0)));
      return { item, index, score };
    })
    .filter((entry) => entry.score > 0)
    .sort((a, b) => b.score - a.score || a.index - b.index)
    .map((entry) => entry.item);
}
