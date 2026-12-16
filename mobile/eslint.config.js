// Y-01-T03: ESLint 9 flat config — Expo's flat preset + React Native accessibility rules.
//
// eslint-plugin-react-native-a11y 3.5 still declares `eslint <= 8` as its peer and only ships
// eslintrc-style `configs`. Its rules use no API removed in ESLint 9 (no context.getScope /
// getAncestors), so we register the plugin object and its `configs.all.rules` in a flat block
// ourselves; the peer warning from pnpm is expected and harmless. If a future ESLint drops
// something the rules rely on, `pnpm --filter @numo9/mobile lint` fails loudly (not silently).
const { defineConfig, globalIgnores } = require("eslint/config");
const expoConfig = require("eslint-config-expo/flat");
const a11y = require("eslint-plugin-react-native-a11y");
// `globals` is not a direct dependency (no new deps, brief): take the copy eslint-config-expo uses.
const globals = require(
  require.resolve("globals", { paths: [require.resolve("eslint-config-expo/flat")] }),
);

module.exports = defineConfig([
  globalIgnores([
    "node_modules/**",
    ".expo/**",
    "dist/**",
    "android/**",
    "ios/**",
    "coverage/**",
    "locales/**",
    "expo-env.d.ts",
    // Generated files (Y-01-T04 tokens, Y-01-T12 OpenAPI types) — regenerated, never edited.
    "src/theme/tokens.ts",
    "src/api/schema.d.ts",
  ]),
  expoConfig,
  {
    files: ["**/*.{js,jsx,ts,tsx}"],
    plugins: { "react-native-a11y": a11y },
    rules: {
      ...a11y.configs.all.rules,
      // A hint is optional (brief: role + label, "+ hint/state" where useful); the rule would
      // demand one on every labelled element.
      "react-native-a11y/has-accessibility-hint": "off",
    },
  },
  {
    files: ["**/*.{ts,tsx}"],
    rules: {
      "@typescript-eslint/no-explicit-any": "error",
      "@typescript-eslint/ban-ts-comment": ["error", { "ts-ignore": true, "ts-nocheck": true }],
      "@typescript-eslint/no-unused-vars": [
        "error",
        { argsIgnorePattern: "^_", varsIgnorePattern: "^_", ignoreRestSiblings: true },
      ],
    },
  },
  {
    // Node-side files: configs and generator scripts.
    files: ["*.config.{js,cjs,mjs,ts}", "babel.config.js", "metro.config.js", "scripts/**"],
    languageOptions: { globals: { ...globals.node } },
    // eslint-plugin-import cannot read prettier 3's ESM named exports (format, resolveConfig).
    rules: { "import/namespace": "off" },
  },
  {
    files: ["**/*.test.{ts,tsx}", "**/__tests__/**", "src/test/**"],
    languageOptions: { globals: { ...globals.jest } },
  },
]);
