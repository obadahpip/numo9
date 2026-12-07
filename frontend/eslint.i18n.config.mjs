/**
 * i18n lint rules (S-01-T10; ICU validity and no concatenation, X-01-T15). Used on its own by
 * the CI i18n job
 * (`pnpm run lint:i18n`) and included in the main eslint.config.mjs.
 */
import tsParser from "@typescript-eslint/parser";
import formatjs from "eslint-plugin-formatjs";

import numo9i18n from "./eslint/no-message-concat.mjs";

export const i18nConfig = [
  {
    ignores: [".next/**", "node_modules/**", "coverage/**", "next-env.d.ts"],
  },
  {
    files: ["src/**/*.{ts,tsx}"],
    ignores: ["src/**/*.test.{ts,tsx}"],
    languageOptions: {
      parser: tsParser,
      parserOptions: { ecmaFeatures: { jsx: true } },
    },
    plugins: { formatjs, "numo9-i18n": numo9i18n },
    rules: {
      // No hard-coded user-visible text in JSX children or accessible/text attributes.
      "formatjs/no-literal-string-in-jsx": [
        "error",
        {
          props: {
            include: [
              ["*", "{aria-label,aria-description,aria-placeholder,alt,title,placeholder,label}"],
            ],
          },
        },
      ],
      "formatjs/enforce-default-message": ["error", "literal"],
      "formatjs/enforce-description": ["error", "literal"],
      "formatjs/no-multiple-whitespaces": "error",
      // ICU validity (X-01-T15): the default message parses as ICU MessageFormat, every plural
      // has an `other` case, and a sentence is never built by concatenation.
      "formatjs/no-invalid-icu": "error",
      "formatjs/enforce-plural-rules": ["error", { other: true }],
      "numo9-i18n/no-message-concat": "error",
    },
  },
];

/**
 * Run on its own, this config has no react-hooks plugin: a stub keeps the source's
 * `eslint-disable-next-line react-hooks/exhaustive-deps` comments from failing as unknown rules.
 * The main eslint.config.mjs imports `i18nConfig` (the real plugin comes from next there).
 */
const reactHooksStub = {
  rules: { "exhaustive-deps": { meta: { schema: [] }, create: () => ({}) } },
};

const standaloneConfig = [
  ...i18nConfig,
  {
    plugins: { "react-hooks": reactHooksStub },
    linterOptions: { reportUnusedDisableDirectives: "off" },
  },
];

export default standaloneConfig;
