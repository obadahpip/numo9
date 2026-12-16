// Y-01-T28: deep links and universal links — import from "@/links".
export { LinkScreen } from "./LinkScreen";
export { redirectLink, sharedFileRoute } from "./nativeIntent";
export {
  LINK_HOSTS,
  LINK_KINDS,
  isLinkId,
  isLinkKind,
  linkExperience,
  linkPathOf,
  linkRoute,
  parseRecordLink,
  recordRoute,
  type LinkKind,
  type RecordLink,
} from "./parse";
export { clearPendingLink, rememberLink, usePendingLink } from "./pending";
