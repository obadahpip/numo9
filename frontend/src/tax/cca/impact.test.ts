import { liveImpact, optimalClaims, optimalForRow } from "./impact";
import { ROWS } from "./fixtures";

/** I-03-T20 — the client's impact arithmetic matches the server's (I-03-T12 / T13 fixtures). */
it("full claim: NI 500 → (1,300.00), loss created and carried forward 1,300.00", () => {
  const impact = liveImpact("500.00", ROWS, {});
  expect(impact).toMatchObject({
    claim: "1800.00",
    maxCca: "1800.00",
    niAfter: "-1300.00",
    lossCreated: "1300.00",
    lossIncreased: "0.00",
    carryForward: "1300.00",
    unclaimed: "0.00",
    effect: "creates",
  });
});

it("typed claims override the saved ones; unreadable text keeps the saved claim", () => {
  const impact = liveImpact("500.00", ROWS, { "8": "500.00", "10": "0.00" });
  expect(impact).toMatchObject({ claim: "500.00", niAfter: "0.00", effect: "none" });
  expect(liveImpact("500.00", ROWS, { "8": null }).claim).toBe("1800.00");
});

it("a loss year: the whole claim increases the loss", () => {
  const impact = liveImpact("-200.00", ROWS, {});
  expect(impact).toMatchObject({
    niAfter: "-2000.00",
    lossCreated: "0.00",
    lossIncreased: "1800.00",
    carryForward: "2000.00",
    effect: "increases",
  });
});

it("optimal: NI 500 claims 500 in class order; a row takes what the others leave", () => {
  expect(optimalClaims("500.00", ROWS)).toEqual({ "8": "500.00", "10": "0.00" });
  expect(optimalClaims("-10.00", ROWS)).toEqual({ "8": "0.00", "10": "0.00" });
  expect(optimalClaims("5000.00", ROWS)).toEqual({ "8": "1000.00", "10": "800.00" });
  expect(optimalForRow("500.00", ROWS, "10", { "8": "300.00" })).toBe("200.00");
  expect(optimalForRow("500.00", ROWS, "10", {})).toBe("0.00");
});
