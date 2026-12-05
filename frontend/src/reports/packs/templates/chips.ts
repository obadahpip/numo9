/**
 * Placeholder chips (K-06-T10): the template text as segments — plain text and placeholders —
 * so the editor shows chips, never the stored `{{ name }}` syntax, and turns what is edited back
 * into the stored text. Mirrors the server's scan (numo9.packs.placeholders): anything between
 * double braces is a placeholder, known or not.
 */
export type Segment = { text: string } | { placeholder: string };

const TOKEN = /\{\{\s*([^{}]*?)\s*\}\}/g;

export function segments(line: string): Segment[] {
  const out: Segment[] = [];
  let last = 0;
  for (const match of line.matchAll(TOKEN)) {
    const at = match.index ?? 0;
    if (at > last) out.push({ text: line.slice(last, at) });
    out.push({ placeholder: match[1] ?? "" });
    last = at + match[0].length;
  }
  if (last < line.length) out.push({ text: line.slice(last) });
  return out;
}

export const token = (name: string) => `{{ ${name} }}`;

/** The stored text of the editor's DOM: one child element per line; chips carry their name. */
export function serialise(root: HTMLElement): string {
  const lines: string[] = [];
  root.childNodes.forEach((node) => {
    let line = "";
    const walk = (child: Node) => {
      if (child.nodeType === Node.TEXT_NODE) line += child.textContent ?? "";
      else if (child instanceof HTMLElement) {
        if (child.dataset.placeholder !== undefined) line += token(child.dataset.placeholder);
        else if (child.tagName === "BR") return;
        else child.childNodes.forEach(walk);
      }
    };
    walk(node);
    lines.push(line.replace(/ /g, " "));
  });
  return lines.join("\n");
}
