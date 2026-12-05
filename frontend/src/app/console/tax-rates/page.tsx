import { AppShell } from "@/components/AppShell";
import { ConsoleFrame } from "@/console/shell/ConsoleFrame";
import { getFormatMessage } from "@/i18n/server";
import { ratesMessages as m } from "@/tax/corporate/rates/messages";
import { RatesScreen } from "@/tax/corporate/rates/RatesScreen";

/** Platform console → Corporate tax rates (G-08-T17), `/console/tax-rates`
 * (platform.tax_rates.manage). */
export default async function ConsoleTaxRatesPage() {
  const fm = await getFormatMessage();
  return (
    <AppShell section={fm(m.consoleCrumb)}>
      <ConsoleFrame current="/console/tax-rates">
        <RatesScreen mode="platform" />
      </ConsoleFrame>
    </AppShell>
  );
}
