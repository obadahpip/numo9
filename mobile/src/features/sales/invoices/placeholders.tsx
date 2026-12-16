// Y-02-T13: stand-ins for the invoice screens Y-02-T16…T18 build next (create, edit/revise,
// approve & send). The detail screen already navigates to them (./navigation.ts); the next agent
// replaces each export with the real screen — the routes in app/invoices/ stay one line.
import { Stack, useLocalSearchParams } from "expo-router";
import { View } from "react-native";

import { useT } from "@/i18n";
import { EmptyState, useTheme } from "@/ui";

type Placeholder = "create" | "edit" | "send";

function InvoicePlaceholder({ screen }: { screen: Placeholder }) {
  const theme = useTheme();
  const t = useT("mobileInvoices.placeholder");
  const { id } = useLocalSearchParams<{ id?: string }>();
  return (
    <View
      testID={`invoice-placeholder-${screen}`}
      style={{
        flex: 1,
        justifyContent: "center",
        padding: theme.space["4"],
        backgroundColor: theme.colors.surface.default,
      }}
    >
      <Stack.Screen options={{ title: t("title", { screen }) }} />
      <EmptyState
        icon="document"
        title={t("title", { screen })}
        body={id ? `${t("body")} (${String(id).slice(0, 8)})` : t("body")}
      />
    </View>
  );
}

/** Y-02-T16 — route /invoices/new. */
export function InvoiceCreateScreen() {
  return <InvoicePlaceholder screen="create" />;
}

/** Y-02-T18 — route /invoices/[id]/edit (a draft is edited, a posted invoice revised). */
export function InvoiceEditScreen() {
  return <InvoicePlaceholder screen="edit" />;
}

/** Y-02-T17 — route /invoices/[id]/send (approve & send confirm). */
export function InvoiceSendScreen() {
  return <InvoicePlaceholder screen="send" />;
}
