// Y-01-T36: find every API path the app's source calls, so the endpoint manifest can't fall
// behind (src/api/__tests__/endpoints-manifest.test.ts).
//
// A path is a string literal (or a template literal) that starts with `/api/` or `/oauth/`:
//
//   api.GET("/api/v1/o/{org}/invoices/{public_id}", …)   → GET  /api/v1/o/{}/invoices/{}
//   export const TOKEN_PATH = "/oauth/token/";            → (any) /oauth/token/
//   `/api/v1/o/${org}/entitlements`                       → (any) /api/v1/o/{}/entitlements
//
// The method is known when the literal is the first argument of `.GET(` / `.POST(` / … (the
// openapi-fetch client); otherwise any method of the manifest matches. Comments are ignored.
import * as fs from "node:fs";
import * as path from "node:path";

import ts from "typescript";

import { METHODS, normalizePath, type Method } from "./manifest";

export interface FoundPath {
  file: string;
  line: number;
  /** Normalised (`{}` for every parameter, no query). */
  path: string;
  method: Method | null;
}

const API_PATH = /^\/(api|oauth)\//;

function literalText(node: ts.Node): string | null {
  if (ts.isStringLiteral(node) || ts.isNoSubstitutionTemplateLiteral(node)) return node.text;
  if (ts.isTemplateExpression(node)) {
    return node.head.text + node.templateSpans.map((s) => `\${}${s.literal.text}`).join("");
  }
  return null;
}

function methodOf(node: ts.Node): Method | null {
  const call = node.parent;
  if (!call || !ts.isCallExpression(call) || call.arguments[0] !== node) return null;
  const callee = call.expression;
  if (!ts.isPropertyAccessExpression(callee)) return null;
  const name = callee.name.text;
  return (METHODS as readonly string[]).includes(name) ? (name as Method) : null;
}

/** API paths in one source text. */
export function scanSource(text: string, file = "source.tsx"): FoundPath[] {
  const kind = file.endsWith(".tsx") ? ts.ScriptKind.TSX : ts.ScriptKind.TS;
  const source = ts.createSourceFile(file, text, ts.ScriptTarget.Latest, true, kind);
  const found: FoundPath[] = [];
  const visit = (node: ts.Node): void => {
    const literal = literalText(node);
    if (literal !== null && API_PATH.test(literal)) {
      const { line } = source.getLineAndCharacterOfPosition(node.getStart(source));
      found.push({ file, line: line + 1, path: normalizePath(literal), method: methodOf(node) });
    }
    ts.forEachChild(node, visit);
  };
  visit(source);
  return found;
}

const SKIP_DIR = new Set(["__tests__", "node_modules", "test"]);

function isSource(name: string): boolean {
  return (
    /\.(ts|tsx)$/.test(name) && !name.endsWith(".d.ts") && !/\.(test|spec)\.(ts|tsx)$/.test(name)
  );
}

/** API paths in every app source file under `roots` (tests, test helpers and .d.ts skipped). */
export function scanTree(roots: readonly string[], relativeTo: string): FoundPath[] {
  const found: FoundPath[] = [];
  const walk = (dir: string): void => {
    for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
      const full = path.join(dir, entry.name);
      if (entry.isDirectory()) {
        if (!SKIP_DIR.has(entry.name)) walk(full);
      } else if (isSource(entry.name)) {
        const file = path.relative(relativeTo, full);
        found.push(...scanSource(fs.readFileSync(full, "utf8"), file));
      }
    }
  };
  for (const root of roots) if (fs.existsSync(root)) walk(root);
  return found;
}
