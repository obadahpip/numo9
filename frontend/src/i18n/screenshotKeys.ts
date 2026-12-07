/**
 * Screenshot context (X-01-T24): which message keys a page shows. Pages are captured in the
 * pseudo-locale en-XA, where every message is its en-CA text pseudo-localised (./pseudo.ts) —
 * distinctive enough to find each message in the page text again. ICU arguments (`{amount}`,
 * plural blocks) become wildcards. Messages with no letters of their own (only arguments) can't
 * be identified and are skipped.
 */
import { pseudoLocalise } from "./pseudo";

export interface KeyMatcher {
  key: string;
  pattern: RegExp;
}

function escape(text: string): string {
  return text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

/** Split a message into literal text and top-level ICU argument blocks. */
function parts(message: string): { literal: boolean; text: string }[] {
  const out: { literal: boolean; text: string }[] = [];
  let depth = 0;
  let current = "";
  for (const char of message) {
    if (char === "{") {
      if (depth === 0 && current) {
        out.push({ literal: true, text: current });
        current = "";
      }
      depth += 1;
    }
    current += char;
    if (char === "}") {
      depth = Math.max(0, depth - 1);
      if (depth === 0) {
        out.push({ literal: false, text: current });
        current = "";
      }
    }
  }
  if (current) out.push({ literal: depth === 0, text: current });
  return out;
}

/** The cases of a plural / select block: `{n, plural, one {# x} other {# xs}}` → ["# x", "# xs"]. */
function cases(block: string): string[] | null {
  const match = /^\{\s*[\w-]+\s*,\s*(plural|selectordinal|select)\s*,/.exec(block);
  if (!match) return null;
  const body = block.slice(match[0].length, -1);
  const found: string[] = [];
  let depth = 0;
  let current = "";
  for (const char of body) {
    if (char === "{") {
      if (depth > 0) current += char;
      depth += 1;
    } else if (char === "}") {
      depth -= 1;
      if (depth === 0) {
        found.push(current);
        current = "";
      } else current += char;
    } else if (depth > 0) current += char;
  }
  return found;
}

/** Regex source of a message, and how many letters of its own it has. */
function compile(message: string): { source: string; letters: number } {
  let letters = 0;
  const source = parts(message)
    .map((part) => {
      if (part.literal) {
        letters += (part.text.replace(/[[\]~]/g, "").match(/[A-Za-zÀ-ž]/g) ?? []).length;
        return escape(part.text);
      }
      const branches = cases(part.text);
      if (!branches || branches.length === 0) return "[\\s\\S]*?";
      const compiled = branches.map((branch) => compile(branch.replace(/#/g, "\u0000")));
      letters += Math.min(...compiled.map((c) => c.letters));
      return `(?:${compiled.map((c) => c.source.replace(/\u0000/g, "[\\d\\s.,]+")).join("|")})`;
    })
    .join("");
  return { source, letters };
}

export function keyMatchers(english: Record<string, string>): KeyMatcher[] {
  const matchers: KeyMatcher[] = [];
  for (const [key, message] of Object.entries(english)) {
    const { source, letters } = compile(pseudoLocalise(message));
    if (letters < 2) continue; // only arguments: can't be told apart on a page
    matchers.push({ key, pattern: new RegExp(source.replace(/\s+/g, "\\s+")) });
  }
  return matchers;
}

/** The keys whose pseudo-localised text appears in `text` (page text + accessible names). */
export function keysInText(text: string, matchers: KeyMatcher[]): string[] {
  return matchers.filter((m) => m.pattern.test(text)).map((m) => m.key);
}

/** Flatten a nested catalogue: {a: {b: "x"}} → {"a.b": "x"}. */
export function flatten(tree: Record<string, unknown>, prefix = ""): Record<string, string> {
  const flat: Record<string, string> = {};
  for (const [key, value] of Object.entries(tree)) {
    const path = prefix ? `${prefix}.${key}` : key;
    if (typeof value === "string") flat[path] = value;
    else if (value && typeof value === "object") {
      Object.assign(flat, flatten(value as Record<string, unknown>, path));
    }
  }
  return flat;
}
