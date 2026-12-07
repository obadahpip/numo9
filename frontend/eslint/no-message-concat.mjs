/**
 * `numo9-i18n/no-message-concat` (X-01-T15, ADR-0021): a translated message is a whole sentence.
 *
 * Word order, gender and plurals differ between English and French, so a sentence is never built
 * by gluing a translated message to other text: put the variable part in the message as an ICU
 * argument (`fm(m.dueOn, { date })`) instead. Reported:
 *
 * 1. `+` with a message call on either side: `fm(m.a) + x`, `"Total: " + t("x")`;
 * 2. a template literal mixing a message call with literal words: `` `${fm(m.a)} items` ``.
 *
 * Allowed: joining whole messages with punctuation or spaces only — `` `${fm(a)} · ${fm(b)}` ``,
 * `SEP + fm(b)` where `SEP` is a constant without letters — and the product name ("Numo9", the
 * `allowWords` option) as in the page title `` `${fm(m.title)} · Numo9` ``.
 *
 * Message calls: `fm(…)`, `t(…)`, `formatMessage(…)`, `intl.formatMessage(…)`, `fmt(…)`, and any
 * name passed in the `callees` option.
 */
const DEFAULT_CALLEES = ["fm", "t", "formatMessage", "fmt", "tr"];
const DEFAULT_ALLOWED_WORDS = ["Numo9"];

function calleeName(node) {
  if (node.type !== "CallExpression") return null;
  const callee = node.callee;
  if (callee.type === "Identifier") return callee.name;
  if (callee.type === "MemberExpression" && callee.property.type === "Identifier") {
    return callee.property.name;
  }
  return null;
}

/** @type {import("eslint").Rule.RuleModule} */
export const noMessageConcat = {
  meta: {
    type: "problem",
    docs: { description: "Disallow building sentences by concatenating translated messages" },
    schema: [
      {
        type: "object",
        properties: {
          callees: { type: "array", items: { type: "string" } },
          allowWords: { type: "array", items: { type: "string" } },
        },
        additionalProperties: false,
      },
    ],
    messages: {
      concat:
        "Don't concatenate a translated message ({{name}}(…)) with other text: put the variable " +
        "part into the message as an ICU argument (X-01-T15).",
    },
  },
  create(context) {
    const options = context.options[0] ?? {};
    const callees = new Set([...(options.callees ?? []), ...DEFAULT_CALLEES]);
    const allowed = [...(options.allowWords ?? []), ...DEFAULT_ALLOWED_WORDS];
    const hasWords = (text) => {
      let rest = text;
      for (const word of allowed) rest = rest.split(word).join(" ");
      return /\p{L}/u.test(rest);
    };
    const isMessage = (node) => {
      const name = calleeName(node);
      return name !== null && callees.has(name) ? name : null;
    };
    /** A string literal, or a `const` initialised with one, that has no words (a separator). */
    const isSeparator = (node) => {
      if (node.type === "Literal" && typeof node.value === "string") return !hasWords(node.value);
      if (node.type !== "Identifier") return false;
      for (let scope = context.sourceCode.getScope(node); scope; scope = scope.upper) {
        const variable = scope.set.get(node.name);
        if (!variable) continue;
        const init = variable.defs[0]?.node?.init;
        return Boolean(
          init &&
          init.type === "Literal" &&
          typeof init.value === "string" &&
          !hasWords(init.value),
        );
      }
      return false;
    };
    return {
      BinaryExpression(node) {
        if (node.operator !== "+") return;
        const name = isMessage(node.left) ?? isMessage(node.right);
        if (!name) return;
        const other = isMessage(node.left) ? node.right : node.left;
        if (isMessage(other) || isSeparator(other)) return;
        context.report({ node, messageId: "concat", data: { name } });
      },
      TemplateLiteral(node) {
        const message = node.expressions.map(isMessage).find(Boolean);
        if (!message) return;
        const words = node.quasis.some((quasi) => hasWords(quasi.value.cooked ?? ""));
        if (words) context.report({ node, messageId: "concat", data: { name: message } });
      },
    };
  },
};

const plugin = { rules: { "no-message-concat": noMessageConcat } };

export default plugin;
