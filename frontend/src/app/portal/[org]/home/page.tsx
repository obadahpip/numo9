import { getFormatMessage } from "@/i18n/server";
import { ps } from "@/portal/shellMessages";

export async function generateMetadata() {
  const fm = await getFormatMessage();
  return { title: `${fm(ps.navHome)} · ${fm(ps.brand)}` };
}

/** `/portal/<org>/home` — the home screen arrives with O-05-T05. */
export default function PortalHomePage() {
  return null;
}
