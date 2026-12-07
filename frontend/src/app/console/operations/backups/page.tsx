import { AppShell } from "@/components/AppShell";
import { BackupsScreen } from "@/console/ops/BackupsScreen";
import { m } from "@/console/ops/messages";
import { OpsNav } from "@/console/ops/OpsNav";
import { ConsoleFrame } from "@/console/shell/ConsoleFrame";
import { getFormatMessage } from "@/i18n/server";

/**
 * Platform console → Operations › Backups & restores (S-05-T09), `/console/operations/backups`:
 * backup status for platform staff with platform.ops.view.
 */
export default async function ConsoleBackupsPage() {
  const fm = await getFormatMessage();
  return (
    <AppShell section={fm(m.crumb)}>
      <ConsoleFrame current="/console/operations/backups">
        <div className="flex flex-col gap-4">
          <OpsNav current="/console/operations/backups" />
          <BackupsScreen />
        </div>
      </ConsoleFrame>
    </AppShell>
  );
}
