// Y-03-T16: the mileage preview — kilometres × the CRA per-km rate the server sends
// (GET /api/v1/me/employee/claims/mileage-rate: first-tier rate up to the threshold, second-tier
// rate after it, counting the kilometres you already claimed this year). Integer arithmetic only
// (tenths of a km × ten-thousandths of a dollar), never floats. A PREVIEW: the server prices the
// line when the claim is saved (numo9.purchases.mileage.price_mileage) and its amount is the one
// shown afterwards.
import type { MileageRate } from "./api";

const KM = /^(\d+)(?:[.,](\d*))?$/;
const RATE = /^(\d+)(?:\.(\d+))?$/;

/** "120" / "120.5" / "120,5" → tenths of a km (1205); null when unreadable or zero. */
export function kmTenths(text: string | null | undefined): number | null {
  const match = KM.exec((text ?? "").trim());
  if (!match) return null;
  const whole = Number(match[1]);
  const tenth = Number((match[2] ?? "").slice(0, 1) || "0");
  const value = whole * 10 + tenth;
  return Number.isSafeInteger(value) && value > 0 ? value : null;
}

/** The API's km decimal ("120.0") from tenths. */
export function tenthsToKm(tenths: number): string {
  return `${Math.floor(tenths / 10)}.${tenths % 10}`;
}

/** "0.72" → 7200 (ten-thousandths of a dollar). */
function rateUnits(text: string): number {
  const match = RATE.exec(text.trim());
  if (!match) throw new RangeError(`Not a rate: "${text}"`);
  return Number(match[1]) * 10_000 + Number(((match[2] ?? "") + "0000").slice(0, 4));
}

export interface MileagePreview {
  /** Integer cents. */
  cents: number;
  firstTierKm: number;
  secondTierKm: number;
}

/**
 * The amount of a trip of `tenths` km when `priorTenths` km (this claim's earlier trips) come
 * after the year's `year_to_date_km`: the first-tier rate up to `tier_threshold_km`, the second
 * after. Rounded half up to the cent.
 */
export function mileagePreview(
  tenths: number,
  rate: Pick<
    MileageRate,
    "first_tier_rate" | "second_tier_rate" | "tier_threshold_km" | "year_to_date_km"
  >,
  priorTenths = 0,
): MileagePreview {
  const threshold = rate.tier_threshold_km * 10;
  const used = (kmTenths(rate.year_to_date_km) ?? 0) + priorTenths;
  const first = Math.max(0, Math.min(tenths, threshold - used));
  const second = tenths - first;
  // tenths of a km × 1/10,000 $ = 1/100,000 $; cents = /1,000, half up
  const value = first * rateUnits(rate.first_tier_rate) + second * rateUnits(rate.second_tier_rate);
  return {
    cents: Math.floor((value + 500) / 1000),
    firstTierKm: first / 10,
    secondTierKm: second / 10,
  };
}
