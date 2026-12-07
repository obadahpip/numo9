/**
 * Pseudo-localisation of rendered text (X-01-T18): turns every text node under a root into the
 * en-XA form — accented look-alikes, about 30 % longer, in brackets ("[Šàvé ~~]") — the same
 * transformation as the web app's en-XA catalogue (frontend/src/i18n/pseudo.ts). Used by the
 * Storybook `pseudo` global so design-system components, whose texts come from props, can be
 * checked against long labels without translating every story.
 */
const ACCENTS: Record<string, string> = {
  a: "á",
  b: "ƀ",
  c: "ç",
  d: "ð",
  e: "é",
  f: "ƒ",
  g: "ĝ",
  h: "ĥ",
  i: "î",
  j: "ĵ",
  k: "ķ",
  l: "ļ",
  m: "ɱ",
  n: "ñ",
  o: "ö",
  p: "þ",
  q: "ǫ",
  r: "ŕ",
  s: "š",
  t: "ţ",
  u: "û",
  v: "ṽ",
  w: "ŵ",
  x: "ẋ",
  y: "ý",
  z: "ž",
  A: "Á",
  B: "Ɓ",
  C: "Ç",
  D: "Ð",
  E: "É",
  F: "Ƒ",
  G: "Ĝ",
  H: "Ĥ",
  I: "Î",
  J: "Ĵ",
  K: "Ķ",
  L: "Ļ",
  M: "Ṁ",
  N: "Ñ",
  O: "Ö",
  P: "Þ",
  Q: "Ǫ",
  R: "Ŕ",
  S: "Š",
  T: "Ţ",
  U: "Û",
  V: "Ṽ",
  W: "Ŵ",
  X: "Ẋ",
  Y: "Ý",
  Z: "Ž",
};

const MARK = "⁣"; // invisible separator: marks text already pseudo-localised

export function pseudoText(text: string): string {
  if (!/[A-Za-z]/.test(text) || text.includes(MARK)) return text;
  let letters = 0;
  const accented = [...text].map((char) => {
    const replacement = ACCENTS[char];
    if (replacement) letters += 1;
    return replacement ?? char;
  });
  const leading = text.match(/^\s*/)?.[0] ?? "";
  const trailing = text.match(/\s*$/)?.[0] ?? "";
  const core = accented.join("").trim();
  return `${leading}[${core} ${"~".repeat(Math.ceil(letters * 0.3))}]${MARK}${trailing}`;
}

/** Pseudo-localise every text node under `root` (scripts and styles left alone). */
export function pseudoLocaliseDom(root: Node): void {
  const doc = root.ownerDocument ?? (root as Document);
  const walker = doc.createTreeWalker(root, 4 /* NodeFilter.SHOW_TEXT */);
  const nodes: Text[] = [];
  for (let node = walker.nextNode(); node; node = walker.nextNode()) nodes.push(node as Text);
  for (const node of nodes) {
    const parent = node.parentElement?.tagName;
    if (parent === "SCRIPT" || parent === "STYLE") continue;
    const next = pseudoText(node.data);
    if (next !== node.data) node.data = next;
  }
}

/** Keep `root` pseudo-localised while the story re-renders; returns the stop function. */
export function keepPseudoLocalised(root: Element): () => void {
  pseudoLocaliseDom(root);
  const observer = new MutationObserver(() => pseudoLocaliseDom(root));
  observer.observe(root, { childList: true, subtree: true, characterData: true });
  return () => observer.disconnect();
}
