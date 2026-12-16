// Y-02-T40, Y-02-T41: inventory insights [v2.1].
import { moreScreen } from "@/features/more/moreScreen";

import { InsightsScreen as Insights } from "./InsightsScreen";
import { ReorderScreen as Reorder } from "./ReorderScreen";

export const InsightsScreen = moreScreen(Insights);
export const ReorderScreen = moreScreen(Reorder);
