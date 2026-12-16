// Y-02-T35: tax payment status screens.
import { moreScreen } from "@/features/more/moreScreen";

import { TaxPaymentDetailScreen as Detail } from "./TaxPaymentDetailScreen";
import { TaxPaymentsScreen as List } from "./TaxPaymentsScreen";

export const TaxPaymentsScreen = moreScreen(List);
export const TaxPaymentDetailScreen = moreScreen(Detail);
export { confirmedByObligation } from "./api";
export { STATUS_KEYS, STATUS_TONES } from "./status";
