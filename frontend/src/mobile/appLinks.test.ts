import { GET as aasaRoute } from "@/app/.well-known/apple-app-site-association/route";
import { GET as assetLinksRoute } from "@/app/.well-known/assetlinks.json/route";

import { APP_LINK_PATHS, appleAppSiteAssociation, assetLinks } from "./appLinks";

const FP = Array.from({ length: 32 }, (_, i) => (i + 16).toString(16).toUpperCase()).join(":");

/** Y-01-T28 — the app-link files of the Numo9 app (Universal Links, App Links). */
describe("app links", () => {
  it("AASA names TEAM.bundle and the app's paths", () => {
    expect(appleAppSiteAssociation({ teamId: "ABCDE12345" })).toEqual({
      applinks: {
        details: [
          {
            appIDs: ["ABCDE12345.ca.numo9.app"],
            components: APP_LINK_PATHS.map((path) => ({ "/": path })),
          },
        ],
      },
    });
    expect(APP_LINK_PATHS).toContain("/org/*");
    expect(APP_LINK_PATHS).toContain("/o/*/purchases/bills/*");
  });

  it("AASA lists several bundles, and no app without a valid team id", () => {
    const both = appleAppSiteAssociation({
      teamId: "ABCDE12345",
      iosBundleIds: "ca.numo9.app, ca.numo9.app.preview, bad id",
    });
    expect(both.applinks.details[0]?.appIDs).toEqual([
      "ABCDE12345.ca.numo9.app",
      "ABCDE12345.ca.numo9.app.preview",
    ]);
    expect(appleAppSiteAssociation({}).applinks.details).toEqual([]);
    expect(appleAppSiteAssociation({ teamId: "short" }).applinks.details).toEqual([]);
  });

  it("assetlinks.json delegates to the package with valid fingerprints only", () => {
    expect(assetLinks({ androidFingerprints: `${FP.toLowerCase()}, nope` })).toEqual([
      {
        relation: ["delegate_permission/common.handle_all_urls"],
        target: {
          namespace: "android_app",
          package_name: "ca.numo9.app",
          sha256_cert_fingerprints: [FP],
        },
      },
    ]);
    expect(assetLinks({})).toEqual([]);
  });

  it("is served as JSON at the well-known paths", async () => {
    vi.stubEnv("NUMO9_APPLE_TEAM_ID", "ABCDE12345");
    vi.stubEnv("NUMO9_ANDROID_CERT_SHA256", FP);
    try {
      const aasa = aasaRoute();
      expect(aasa.headers.get("Content-Type")).toBe("application/json");
      expect((await aasa.json()).applinks.details[0].appIDs).toEqual(["ABCDE12345.ca.numo9.app"]);
      const links = assetLinksRoute();
      expect((await links.json())[0].target.sha256_cert_fingerprints).toEqual([FP]);
    } finally {
      vi.unstubAllEnvs();
    }
  });
});
