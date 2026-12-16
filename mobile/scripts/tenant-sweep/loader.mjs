// Y-01-T36: lets plain Node (`node --experimental-strip-types`) run the app's API client outside
// React Native, for scripts/tenant-sweep.ts: resolves the `@/` alias to src/, adds the `.ts`
// extension the app's imports leave out, and replaces the native modules the client touches
// (expo-crypto, expo-application, expo-constants, react-native) with tiny Node shims.
import { existsSync } from "node:fs";
import { fileURLToPath, pathToFileURL } from "node:url";

const SRC = new URL("../../src/", import.meta.url);
const SHIMS = {
  "expo-crypto": "shims/expo-crypto.mjs",
  "expo-application": "shims/expo-application.mjs",
  "expo-constants": "shims/expo-constants.mjs",
  "react-native": "shims/react-native.mjs",
};
const SOURCE_EXT = /\.(mjs|cjs|js|ts|tsx|json)$/;

function withExtension(url) {
  if (SOURCE_EXT.test(url.pathname)) return url;
  for (const suffix of [".ts", ".tsx", "/index.ts"]) {
    const candidate = new URL(url.href + suffix);
    if (existsSync(fileURLToPath(candidate))) return candidate;
  }
  return url;
}

export async function resolve(specifier, context, nextResolve) {
  const shim = SHIMS[specifier];
  if (shim) return { url: new URL(shim, import.meta.url).href, shortCircuit: true };
  if (specifier.startsWith("@/")) {
    const url = withExtension(new URL(specifier.slice(2), SRC));
    return { url: url.href, shortCircuit: true };
  }
  if ((specifier.startsWith("./") || specifier.startsWith("../")) && context.parentURL) {
    const parent = new URL(context.parentURL);
    if (parent.pathname.endsWith(".ts") || parent.pathname.endsWith(".tsx")) {
      const url = withExtension(new URL(specifier, parent));
      return nextResolve(url.href, context);
    }
  }
  return nextResolve(specifier, context);
}

export async function load(url, context, nextLoad) {
  // the app's sources are ES modules (mobile/package.json has no "type": "module")
  if (url.startsWith(pathToFileURL(fileURLToPath(SRC)).href) && url.endsWith(".ts")) {
    return nextLoad(url, { ...context, format: "module-typescript" });
  }
  return nextLoad(url, context);
}
