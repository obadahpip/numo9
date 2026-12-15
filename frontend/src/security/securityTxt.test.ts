import { GET } from "@/app/.well-known/security.txt/route";

import {
  DEFAULT_SECURITY_CONTACT,
  securityContact,
  securityTxt,
  securityTxtExpires,
} from "./securityTxt";

/** S-03-T12 — security.txt (RFC 9116): required fields, expiry under a year, safe contact. */
describe("security.txt", () => {
  it("has Contact and Expires (required), Policy, Canonical and languages", () => {
    const text = securityTxt(new Date("2026-12-14T10:00:00Z"), {
      contact: "mailto:security@numo9.ca",
      origin: "https://www.numo9.ca",
    });
    expect(text.split("\n")).toEqual([
      "Contact: mailto:security@numo9.ca",
      "Expires: 2027-11-30T23:59:59.000Z",
      "Policy: https://www.numo9.ca/en/legal/security",
      "Canonical: https://www.numo9.ca/.well-known/security.txt",
      "Preferred-Languages: en, fr",
      "",
    ]);
  });

  it("expires less than a year ahead, whatever the day", () => {
    for (const day of ["2026-01-01T00:00:00Z", "2026-02-28T23:59:59Z", "2026-12-31T12:00:00Z"]) {
      const now = new Date(day);
      const expires = new Date(securityTxtExpires(now)).getTime();
      expect(expires).toBeGreaterThan(now.getTime() + 330 * 86_400_000);
      expect(expires).toBeLessThan(now.getTime() + 365 * 86_400_000);
    }
  });

  it("names only a mailto: or https: contact (anything else falls back to the default)", () => {
    expect(securityContact("mailto:psirt@example.ca")).toBe("mailto:psirt@example.ca");
    expect(securityContact("https://example.ca/report")).toBe("https://example.ca/report");
    for (const bad of ["", "security@numo9.ca", "http://example.ca", "mailto:x\nPolicy: y"]) {
      expect(securityContact(bad)).toBe(DEFAULT_SECURITY_CONTACT);
    }
  });

  it("is served as plain text", async () => {
    const response = GET();
    expect(response.headers.get("Content-Type")).toBe("text/plain; charset=utf-8");
    const body = await response.text();
    expect(body).toMatch(/^Contact: mailto:security@numo9\.ca\nExpires: \d{4}-\d\d-\d\dT/);
  });
});
