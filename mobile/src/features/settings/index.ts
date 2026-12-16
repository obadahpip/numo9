// Y-02-T44, Y-04-T08: Settings and the account-deletion request.
import { moreScreen } from "@/features/more/moreScreen";

import { DeleteAccountScreen as Delete } from "./DeleteAccountScreen";
import { SettingsScreen as Settings } from "./SettingsScreen";

export const SettingsScreen = moreScreen(Settings);
export const DeleteAccountScreen = moreScreen(Delete);
export { signOutOtherDevices } from "./api";
export {
  ACCOUNT_DELETION_WEB_PATH,
  DEFAULT_PRIVACY_URL,
  DEFAULT_SUPPORT_URL,
  privacyUrl,
  supportUrl,
} from "./links";
