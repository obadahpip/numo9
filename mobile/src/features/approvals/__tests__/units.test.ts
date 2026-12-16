// Y-02-T25 / T26: the pure parts — zoom arithmetic (pinch, double-tap, pan bounds), the mapping of
// the backend's refusal codes, the per-person reason templates and the document kinds.
import { ConflictError, errorFromResponse, RetryableError } from "@/api";
import { decisionProblem } from "@/features/approvals/decisionErrors";
import { cacheName, documentKind } from "@/features/approvals/files";
import {
  MAX_SAVED,
  quickReplies,
  rememberReason,
  savedReasons,
} from "@/features/approvals/reasonTemplates";
import {
  DOUBLE_TAP_SCALE,
  MAX_SCALE,
  clampOffset,
  clampScale,
  isDoubleTap,
  pinchScale,
  spread,
  toggleScale,
  zoomPercent,
} from "@/features/approvals/zoom";

function refusal(status: number, body: Record<string, unknown>) {
  return errorFromResponse(new Response(null, { status }), body, "mob-1");
}

describe("zoom", () => {
  test("pinch scales by the fingers' spread, clamped to 1×…4×", () => {
    expect(
      spread([
        { x: 0, y: 0 },
        { x: 30, y: 40 },
      ]),
    ).toBe(50);
    expect(spread([{ x: 0, y: 0 }])).toBe(0);
    expect(pinchScale(1, 50, 100)).toBe(2);
    expect(pinchScale(2, 50, 25)).toBe(1);
    expect(pinchScale(3, 50, 200)).toBe(MAX_SCALE);
    expect(pinchScale(1, 0, 100)).toBe(1);
    expect(clampScale(Number.NaN)).toBe(1);
  });
  test("double-tap toggles 1× ↔ 2.5× within 300 ms", () => {
    expect(isDoubleTap(null, 1000)).toBe(false);
    expect(isDoubleTap(1000, 1250)).toBe(true);
    expect(isDoubleTap(1000, 1400)).toBe(false);
    expect(toggleScale(1)).toBe(DOUBLE_TAP_SCALE);
    expect(toggleScale(3)).toBe(1);
    expect(zoomPercent(2.5)).toBe(250);
  });
  test("a zoomed image pans only as far as its overflow", () => {
    expect(clampOffset(500, 200, 2)).toBe(100);
    expect(clampOffset(-500, 200, 2)).toBe(-100);
    expect(clampOffset(40, 200, 1)).toBe(0);
  });
});

describe("decisionProblem", () => {
  test("the backend's codes", () => {
    expect(
      decisionProblem(
        refusal(403, {
          code: "approval.limit_exceeded",
          detail: "Above your limit.",
          limit: "5000.00",
          amount: "5001.00",
        }),
      ),
    ).toEqual({ kind: "limit", limit: "5000.00", amount: "5001.00", detail: "Above your limit." });
    expect(decisionProblem(refusal(403, { code: "approval.no_limit", detail: "x" })).kind).toBe(
      "noLimit",
    );
    for (const code of [
      "purchases.bill.self_approval",
      "purchases.expense.self_approval",
      "approval.self_approval",
    ]) {
      expect(decisionProblem(refusal(400, { code, detail: "x" })).kind).toBe("self");
    }
    for (const code of [
      "purchases.bill.not_draft",
      "purchases.bill.not_awaiting_approval",
      "purchases.expense.not_submitted",
    ]) {
      expect(decisionProblem(refusal(400, { code, detail: "x" })).kind).toBe("alreadyDecided");
    }
    expect(decisionProblem(refusal(409, { code: "conflict", detail: "x" }))).toEqual({
      kind: "alreadyDecided",
    });
    expect(refusal(409, {})).toBeInstanceOf(ConflictError);
    expect(
      decisionProblem(
        refusal(400, { code: "purchases.bill.not_routed_to_you", detail: "Routed." }),
      ),
    ).toEqual({ kind: "notRouted", detail: "Routed." });
    expect(
      decisionProblem(refusal(400, { code: "purchases.bill.variance", detail: "v" })).kind,
    ).toBe("variance");
    expect(
      decisionProblem(refusal(400, { code: "purchases.bill.reason_required", detail: "r" })).kind,
    ).toBe("reasonRequired");
    const network = new RetryableError({
      status: 0,
      code: "network",
      message: "x",
      reference: null,
      body: null,
    });
    expect(decisionProblem(network)).toEqual({ kind: "other", error: network });
  });
});

describe("reason templates", () => {
  test("kept per person, newest first, deduplicated, at most five", () => {
    expect(savedReasons("alice")).toEqual([]);
    rememberReason("Wrong supplier", "alice");
    rememberReason("  Duplicate  ", "alice");
    rememberReason("wrong supplier", "alice");
    expect(savedReasons("alice")).toEqual(["wrong supplier", "Duplicate"]);
    expect(savedReasons("bob")).toEqual([]);
    for (let i = 0; i < 8; i += 1) rememberReason(`Reason ${i}`, "alice");
    expect(savedReasons("alice")).toHaveLength(MAX_SAVED);
    expect(savedReasons("alice")[0]).toBe("Reason 7");
    expect(rememberReason("   ", "alice")).toHaveLength(MAX_SAVED);
  });
  test("quick replies: own reasons first, presets not repeated", () => {
    expect(quickReplies(["Wrong supplier", "Duplicate"], ["duplicate", "Late"])).toEqual([
      "duplicate",
      "Late",
      "Wrong supplier",
    ]);
  });
});

describe("documents", () => {
  test("image / PDF by MIME type, else by name", () => {
    expect(documentKind("image/jpeg")).toBe("image");
    expect(documentKind("application/pdf")).toBe("pdf");
    expect(documentKind("", "bistro.HEIC")).toBe("image");
    expect(documentKind(null, "invoice.pdf")).toBe("pdf");
    expect(documentKind("application/zip", "x.zip")).toBe("other");
    expect(cacheName("d0/../x", "Invoice ML.PDF")).toBe("numo9-d0x.pdf");
  });
});
