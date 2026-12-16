// Y-02-T38, Y-02-T39: loans [v2.1].
import { moreScreen } from "@/features/more/moreScreen";

import { LoanDetailScreen as Detail } from "./LoanDetailScreen";
import { LoansScreen as List } from "./LoansScreen";

export const LoansScreen = moreScreen(List);
export const LoanDetailScreen = moreScreen(Detail);
export { splitSchedule, type LoanCard, type LoanSchedule, type ScheduleLine } from "./api";
