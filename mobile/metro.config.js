// Y-01-T02: Metro in a pnpm workspace — watch the repo root so workspace packages
// (@numo9/i18n-format) and the shared catalogues resolve.
const path = require("node:path");
// Y-01-T30: Sentry's Expo Metro config = Expo's default + a Debug ID in every bundle and source map,
// so crashes from store builds and OTA updates are symbolicated (ships in @sentry/react-native).
const { getSentryExpoConfig } = require("@sentry/react-native/metro");

const projectRoot = __dirname;
const workspaceRoot = path.resolve(projectRoot, "..");

const config = getSentryExpoConfig(projectRoot, {
  includeWebReplay: false,
  includeWebFeedback: false,
});
config.watchFolders = [workspaceRoot];
config.resolver.nodeModulesPaths = [
  path.resolve(projectRoot, "node_modules"),
  path.resolve(workspaceRoot, "node_modules"),
];

module.exports = config;
