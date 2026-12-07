import { AppShell } from "@/components/AppShell";
import { MonitoringScreen } from "@/console/ops/MonitoringScreen";
import { m } from "@/console/ops/messages";
import { OpsNav } from "@/console/ops/OpsNav";
import { ConsoleFrame } from "@/console/shell/ConsoleFrame";
import { getFormatMessage } from "@/i18n/server";

/**
 * Platform console → Operations › Monitoring (S-04-T12), `/console/operations/monitoring`:
 * production status, alerts and incidents for platform staff with platform.ops.view (anyone else
 * gets the console's 404 / the API's refusal).
 */
export default async function ConsoleMonitoringPage() {
  const fm = await getFormatMessage();
  return (
    <AppShell section={fm(m.crumb)}>
      <ConsoleFrame current="/console/operations/monitoring">
        <div className="flex flex-col gap-4">
          <OpsNav current="/console/operations/monitoring" />
          <MonitoringScreen />
        </div>
      </ConsoleFrame>
    </AppShell>
  );
}
