// Y-02-T12/T22/T23: the Sales tab (§3.2) — Invoices (the list of Y-02-T12), Quotes (read-only)
// and Customers (lookup), switched by a segmented header; "New invoice" (Y-02-T16) next to it.
import { useRouter } from "expo-router";
import { useState } from "react";
import { View } from "react-native";

import { useT } from "@/i18n";
import { Button, SegmentedFilter, useTheme } from "@/ui";

import { CustomersScreen } from "./customers/CustomersScreen";
import { InvoicesListScreen } from "./invoices/InvoicesListScreen";
import { invoiceRoutes } from "./invoices/navigation";
import { QuotesListScreen } from "./quotes/QuotesListScreen";

export type SalesSection = "invoices" | "quotes" | "customers";

export function SalesTab() {
  const theme = useTheme();
  const t = useT("mobileInvoices.sales");
  const router = useRouter();
  const [section, setSection] = useState<SalesSection>("invoices");
  return (
    <View style={{ flex: 1, backgroundColor: theme.colors.surface.subtle }}>
      <View
        style={{
          gap: theme.space["2"],
          paddingHorizontal: theme.space["4"],
          paddingTop: theme.space["3"],
        }}
      >
        <SegmentedFilter<SalesSection>
          testID="sales-sections"
          accessibilityLabel={t("sections")}
          options={[
            { value: "invoices", label: t("section", { section: "invoices" }) },
            { value: "quotes", label: t("section", { section: "quotes" }) },
            { value: "customers", label: t("section", { section: "customers" }) },
          ]}
          value={section}
          onChange={setSection}
        />
        {section === "invoices" ? (
          <Button
            testID="sales-new-invoice"
            variant="secondary"
            icon="plus"
            label={t("newInvoice")}
            onPress={() => router.push(invoiceRoutes.create())}
          />
        ) : null}
      </View>
      <View style={{ flex: 1 }}>
        {section === "invoices" ? <InvoicesListScreen /> : null}
        {section === "quotes" ? <QuotesListScreen /> : null}
        {section === "customers" ? <CustomersScreen /> : null}
      </View>
    </View>
  );
}
