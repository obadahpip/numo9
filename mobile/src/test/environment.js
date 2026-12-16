// Y-01-T13: Jest environment = jest-expo's native environment + the WHATWG fetch classes of Node.
//
// In the app, `fetch` is expo/fetch (native). Under jest-expo it is a stub whose responses are
// empty, and Response/Request are React Native's polyfills, so MSW (which builds real Response
// objects and patches Node's fetch) cannot serve requests. Before any setup file runs we keep
// Node's own fetch, Request, Response, Headers, FormData and AbortController on
// `globalThis.__NODE_FETCH__`; src/test/setup/10-msw.ts puts them back as the globals.
const {
  TestEnvironment: ExpoNativeEnvironment,
} = require("jest-expo/src/preset/nativeEnvironment");

class Numo9Environment extends ExpoNativeEnvironment {
  constructor(config, context) {
    super(config, context);
    this.global.__NODE_FETCH__ = {
      fetch: globalThis.fetch,
      Request: globalThis.Request,
      Response: globalThis.Response,
      Headers: globalThis.Headers,
      FormData: globalThis.FormData,
      AbortController: globalThis.AbortController,
      AbortSignal: globalThis.AbortSignal,
    };
  }
}

module.exports = Numo9Environment;
module.exports.TestEnvironment = Numo9Environment;
