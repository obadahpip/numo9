// @vitest-environment node
import { fileURLToPath } from "node:url";

import { ESLint } from "eslint";

/**
 * A-10-T13 acceptance: a hard-coded string fails lint. Runs the i18n eslint config (the same one
 * the CI i18n job and `pnpm lint` use) on sample components.
 */
const cwd = fileURLToPath(new URL("../..", import.meta.url));
const eslint = new ESLint({ cwd, overrideConfigFile: "eslint.i18n.config.mjs" });

async function lint(code: string) {
  const [result] = await eslint.lintText(code, { filePath: "src/components/Sample.tsx" });
  return result!.messages.map((message) => `${message.ruleId}: ${message.message}`);
}

describe("i18n lint (A-10-T13)", () => {
  it("rejects hard-coded text in JSX and in accessible attributes", async () => {
    expect(await lint(`export const A = () => <p>Save settings</p>;\n`)).toEqual([
      expect.stringContaining("formatjs/no-literal-string-in-jsx"),
    ]);
    expect(await lint(`export const B = () => <button aria-label="Close">x</button>;\n`)).toEqual(
      expect.arrayContaining([expect.stringContaining("formatjs/no-literal-string-in-jsx")]),
    );
    expect(await lint(`export const C = () => <input placeholder="Search" />;\n`)).toEqual([
      expect.stringContaining("formatjs/no-literal-string-in-jsx"),
    ]);
  });

  it("requires a description and a literal default message on every descriptor", async () => {
    const problems = await lint(
      `import { defineMessages } from "@/i18n";\n` +
        `export const m = defineMessages({ a: { id: "x.a", defaultMessage: "Hi" } });\n`,
    );
    expect(problems).toEqual([expect.stringContaining("formatjs/enforce-description")]);
  });

  it("accepts text that comes from messages", async () => {
    const code =
      `import { defineMessages, useFormatMessage } from "@/i18n";\n` +
      `const m = defineMessages({ save: { id: "x.save", defaultMessage: "Save settings", description: "Button" } });\n` +
      `export function A() {\n  const fm = useFormatMessage();\n  return <button aria-label={fm(m.save)}>{fm(m.save)}</button>;\n}\n`;
    expect(await lint(code)).toEqual([]);
  });
});

describe("ICU validity and no concatenation (X-01-T15)", () => {
  const descriptor = (message: string) =>
    `import { defineMessages } from "@/i18n";\n` +
    `export const m = defineMessages({ a: { id: "x.a", defaultMessage: ${JSON.stringify(
      message,
    )}, description: "d" } });\n`;

  it("rejects invalid ICU and plurals without an other case", async () => {
    expect(await lint(descriptor("Invoice {number"))).toEqual(
      expect.arrayContaining([expect.stringContaining("formatjs/no-invalid-icu")]),
    );
    expect(await lint(descriptor("{count, plural, one {# invoice}}"))).toEqual(
      expect.arrayContaining([expect.stringContaining("formatjs/enforce-plural-rules")]),
    );
    expect(await lint(descriptor("{count, plural, one {# invoice} other {# invoices}}"))).toEqual(
      [],
    );
  });

  it("rejects sentences built by concatenation, allows separators and the product name", async () => {
    const component = (body: string) =>
      `import { defineMessages, useFormatMessage } from "@/i18n";\n` +
      `const m = defineMessages({ a: { id: "x.a", defaultMessage: "Due", description: "d" } });\n` +
      `const SEP = " · ";\n` +
      `export function A({ x }: { x: string }) {\n  const fm = useFormatMessage();\n  return <p>{${body}}</p>;\n}\n`;
    const concat = async (body: string) =>
      (await lint(component(body))).filter((p) => p.startsWith("numo9-i18n/no-message-concat"));
    expect(await concat("fm(m.a) + x")).toHaveLength(1);
    expect(await concat('"Total: " + fm(m.a)')).toHaveLength(1);
    expect(await concat("`${fm(m.a)} on ${x}`")).toHaveLength(1);
    expect(await concat("SEP + fm(m.a)")).toEqual([]);
    expect(await concat("`${fm(m.a)} · ${x}`")).toEqual([]);
    expect(await concat("`${fm(m.a)} · Numo9`")).toEqual([]);
  });
});
