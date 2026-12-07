import type { MyOrganisation } from "@/org/myOrganisations";

import {
  PENDING_SUBSCRIPTION_KEY,
  readPendingSubscription,
  savePendingSubscription,
} from "../funnel/subscribeIntent";
import { choiceFrom, organisationToSubscribe } from "./SubscribeRedirect";

const org = (id: string, role: string | null, status = "active"): MyOrganisation => ({
  id,
  name: id,
  status,
  time_zone: "America/Toronto",
  membership: role ? { role } : null,
  via_practices: [],
});

describe("Subscribe now path (Q-01-T17)", () => {
  beforeEach(() => window.localStorage.clear());

  it("subscribes the organisation the user owns, a trial first", () => {
    expect(
      organisationToSubscribe([org("a", "admin"), org("b", "owner"), org("c", "owner", "trial")])
        ?.id,
    ).toBe("c");
    expect(organisationToSubscribe([org("a", null), org("b", "owner")])?.id).toBe("b");
    expect(organisationToSubscribe([org("a", "admin")])).toBeNull();
  });

  it("takes the choice from the URL, else from the trial funnel's memory (7 days)", () => {
    expect(choiceFrom(new URLSearchParams("package=growth&interval=year"))).toEqual({
      package: "growth",
      interval: "year",
    });
    expect(choiceFrom(new URLSearchParams("package=<script>"))).toBeNull();
    savePendingSubscription("complete", "month");
    expect(choiceFrom(new URLSearchParams(""))).toEqual({ package: "complete", interval: "month" });
    const stored = JSON.parse(window.localStorage.getItem(PENDING_SUBSCRIPTION_KEY)!);
    expect(readPendingSubscription(stored.at + 8 * 24 * 60 * 60 * 1000)).toBeNull();
  });
});
