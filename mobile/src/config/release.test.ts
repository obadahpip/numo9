import { currentReleaseName, PRODUCTION_APP_ID, releaseName } from "./release";

jest.mock("expo-application", () => ({
  applicationId: "ca.numo9.app",
  nativeApplicationVersion: "1.2.0",
  nativeBuildVersion: "42",
}));

test("release name is <bundle id>@<semantic version>+<build>", () => {
  expect(releaseName(PRODUCTION_APP_ID, "1.2.0", 42)).toBe("ca.numo9.app@1.2.0+42");
  expect(releaseName("ca.numo9.app.preview", "1.2.0", "7")).toBe("ca.numo9.app.preview@1.2.0+7");
});

test("refuses versions and builds that would split release health", () => {
  expect(() => releaseName(PRODUCTION_APP_ID, "1.2", 1)).toThrow("not a semantic version");
  expect(() => releaseName(PRODUCTION_APP_ID, "1.2.0-beta", 1)).toThrow("not a semantic version");
  expect(() => releaseName(PRODUCTION_APP_ID, "1.2.0", "42a")).toThrow("not a build number");
});

test("the running binary reports its native version and build", () => {
  expect(currentReleaseName()).toBe("ca.numo9.app@1.2.0+42");
});
