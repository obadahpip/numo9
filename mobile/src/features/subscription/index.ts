// Y-02-T36, Y-02-T37: subscription status and the feature matrix ("What's in my package").
import { moreScreen } from "@/features/more/moreScreen";

import { PackageMatrixScreen as Matrix } from "./PackageMatrixScreen";
import { SubscriptionScreen as Subscription } from "./SubscriptionScreen";

export const SubscriptionScreen = moreScreen(Subscription);
export const PackageMatrixScreen = moreScreen(Matrix);
export { matrixGroups, type MatrixGroup } from "./matrix";
