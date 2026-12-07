import { getFormatMessage } from "@/i18n/server";
import { PortalPicker } from "@/portal/PortalPicker";
import { ps } from "@/portal/shellMessages";

export async function generateMetadata() {
  const fm = await getFormatMessage();
  return { title: `${fm(ps.pickerTitle)} · Numo9` };
}

/** `/portal` (O-05-T02): the organisations whose client portal the person may open. */
export default function PortalRoot() {
  return <PortalPicker />;
}
