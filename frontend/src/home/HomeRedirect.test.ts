import { landingFor } from "./HomeRedirect";
import type { MyOrganisation } from "@/org/myOrganisations";

const org = (id: string, member: boolean, practice?: string): MyOrganisation => ({
  id,
  name: id,
  status: "active",
  time_zone: "America/Toronto",
  membership: member ? { role: "owner" } : null,
  via_practices: practice
    ? [
        {
          practice_id: practice,
          practice_name: "P",
          practice_role: "accountant",
          assignment_role: "accountant",
          assigned_staff: true,
        },
      ]
    : [],
});

describe("landingFor", () => {
  it("opens the first organisation the user is a member of", () => {
    expect(landingFor([org("a", false, "p1"), org("b", true)])).toBe("/o/b/home");
  });
  it("opens the practice workspace when the user acts through a practice only", () => {
    expect(landingFor([org("a", false, "p1")])).toBe("/p/p1/directory");
  });
  it("returns null without any organisation", () => {
    expect(landingFor([])).toBeNull();
  });
});
