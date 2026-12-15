import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { AppEditorScreen } from "@/console/companion-apps/AppEditorScreen";
import { c } from "@/console/companion-apps/messages";
import { ConsoleFrame } from "@/console/shell/ConsoleFrame";
import { getFormatMessage } from "@/i18n/server";

const KEY = /^[a-z][a-z0-9_-]{1,29}$/;

/** Platform console → Companion apps → one app (W-02-T23), `/console/companion-apps/:key`. */
export default async function ConsoleCompanionAppPage({
  params,
}: {
  params: Promise<{ key: string }>;
}) {
  const { key } = await params;
  if (!KEY.test(key)) notFound();
  const fm = await getFormatMessage();
  return (
    <AppShell section={fm(c.crumb)}>
      <ConsoleFrame current="/console/companion-apps">
        <AppEditorScreen appKey={key} />
      </ConsoleFrame>
    </AppShell>
  );
}
