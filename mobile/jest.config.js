// Y-01-T03: jest-expo + React Native Testing Library.
// Every file in src/test/setup/ runs before each test file (native-module mocks, MSW server…),
// so features add their own setup file instead of editing a shared one.
const fs = require("node:fs");
const path = require("node:path");

const setupDir = path.join(__dirname, "src", "test", "setup");
const setupFiles = fs.existsSync(setupDir)
  ? fs
      .readdirSync(setupDir)
      .filter((name) => /\.(ts|tsx|js)$/.test(name))
      .sort()
      .map((name) => path.join(setupDir, name))
  : [];

module.exports = {
  preset: "jest-expo",
  setupFilesAfterEnv: setupFiles,
  testPathIgnorePatterns: ["/node_modules/", "<rootDir>/src/i18n/contract.test.ts"],
  transformIgnorePatterns: [
    "node_modules/(?!(\\.pnpm|(jest-)?react-native|@react-native(-community)?|expo(nent)?|@expo(nent)?/.*|@expo-google-fonts/.*|react-navigation|@react-navigation/.*|@sentry/react-native|react-native-svg|@shopify/flash-list|react-native-mmkv|react-native-nitro-modules|react-native-qrcode-svg|i18next|react-i18next|i18next-icu|intl-messageformat|@formatjs|@numo9))",
  ],
  moduleNameMapper: {
    "^@/(.*)$": "<rootDir>/src/$1",
  },
};
