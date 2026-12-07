import { getFormatMessage } from "@/i18n/server";
import { PortalHome } from "@/portal/home/PortalHome";
import { ps } from "@/portal/shellMessages";

export async function generateMetadata() {
  const fm = await getFormatMessage();
  return { title: `${fm(ps.navHome)} · ${fm(ps.brand)}` };
}

/** `/portal/<org>/home` — what needs you (O-05-T05). */
export default function PortalHomePage() {
  return <PortalHome />;
}
