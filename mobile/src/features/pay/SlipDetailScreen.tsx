// Y-03-T09: one tax slip — the boxes as the employer issued them (box number, the CRA name in the
// person's language, the value), "Amended" with its note, and the employee copy's PDF (save on the
// phone, open, share). An RL-1 has no PDF here (the server says why). Screenshots are blocked.
import { Stack, useLocalSearchParams } from "expo-router";
import { useCallback } from "react";
import { ScrollView, View } from "react-native";

import { QueryErrorView } from "@/errors";
import { useFormat } from "@/format";
import { useT } from "@/i18n";
import { useScreenCaptureBlock } from "@/privacy";
import { useApi } from "@/shell/api";
import { AmountText, Card, SkeletonList, StatusChip, Text, useTheme } from "@/ui";

import { fetchSlipPdf, useEmployeeOrg, useSlip, type SlipDetail } from "./api";
import { useSlipNames } from "./PayTab";
import { PdfActions } from "./PdfActions";
import { pdfFileName } from "./pdfFiles";

const MONEY = /^-?\d+(\.\d+)?$/;

export interface SlipBox {
  box: string;
  label: string;
  /** A decimal amount (shown as money) or the box's text (codes, yes/no…). */
  amount: string | null;
  text: string | null;
}

/** The boxes in box order ("14" < "16" < "16A" < "22"), each a money amount or a text value. */
export function slipBoxes(slip: Pick<SlipDetail, "boxes" | "box_labels">): SlipBox[] {
  const order = (box: string) => [parseInt(box, 10) || 0, box] as const;
  return Object.keys(slip.boxes ?? {})
    .sort((a, b) => {
      const [na, sa] = order(a);
      const [nb, sb] = order(b);
      return na - nb || sa.localeCompare(sb);
    })
    .map((box) => {
      const raw = slip.boxes[box];
      const value = raw === null || raw === undefined ? "" : String(raw);
      const money = typeof raw !== "boolean" && MONEY.test(value);
      return {
        box,
        label: slip.box_labels?.[box] ?? "",
        amount: money ? value : null,
        text: money ? null : value,
      };
    });
}

export function SlipDetailScreen() {
  useScreenCaptureBlock();
  const theme = useTheme();
  const ts = useT("selfService.slips");
  const te = useT("mobileEmployee.slips");
  const { id } = useLocalSearchParams<{ id: string }>();
  const api = useApi();
  const { orgId, timeZone } = useEmployeeOrg();
  const f = useFormat(timeZone);
  const names = useSlipNames();
  const slip = useSlip(id);
  const fetchLink = useCallback(
    () => fetchSlipPdf(api, orgId as string, id as string, true),
    [api, orgId, id],
  );

  if (slip.isPending) {
    return (
      <View testID="slip-loading" style={{ padding: theme.space["4"] }}>
        <Card>
          <SkeletonList rows={5} />
        </Card>
      </View>
    );
  }
  if (slip.isError || !slip.data) {
    return (
      <QueryErrorView
        testID="slip-error"
        error={slip.error}
        org={orgId}
        onRetry={() => void slip.refetch()}
        retrying={slip.isFetching}
      />
    );
  }
  const data = slip.data;
  const { title, name } = names(data);
  return (
    <ScrollView
      testID="slip-detail"
      style={{ backgroundColor: theme.colors.surface.subtle }}
      contentContainerStyle={{ padding: theme.space["4"], gap: theme.space["4"] }}
    >
      <Stack.Screen options={{ title }} />
      <Card testID="slip-summary">
        <Text variant="title" accessibilityRole="header">
          {title}
        </Text>
        {name ? <Text tone="muted">{name}</Text> : null}
        <Text>{ts("year", { year: data.tax_year })}</Text>
        {data.province ? (
          <Text variant="caption" tone="muted">
            {ts("province", { province: data.province })}
          </Text>
        ) : null}
        {data.issued_at ? (
          <Text variant="caption" tone="muted">
            {ts("issued", { date: f.date(data.issued_at, { style: "long" }) })}
          </Text>
        ) : null}
        {data.amended ? (
          <View style={{ gap: theme.space["1"], marginTop: theme.space["2"] }}>
            <StatusChip label={ts("amended")} tone="warning" testID="slip-amended" />
            <Text>{ts("amendedNote")}</Text>
          </View>
        ) : null}
      </Card>
      <Card testID="slip-boxes">
        <View style={{ flexDirection: "row", gap: theme.space["2"] }}>
          <Text variant="label" tone="muted" style={{ width: 56 }}>
            {ts("box")}
          </Text>
          <Text variant="label" tone="muted" style={{ flex: 1 }}>
            {ts("boxName")}
          </Text>
          <Text variant="label" tone="muted">
            {ts("amount")}
          </Text>
        </View>
        {slipBoxes(data).map((box) => (
          <View
            key={box.box}
            testID={`slip-box-${box.box}`}
            accessible
            accessibilityLabel={`${ts("box")} ${box.box}, ${box.label}`}
            style={{
              flexDirection: "row",
              flexWrap: "wrap",
              gap: theme.space["2"],
              paddingVertical: theme.space["2"],
            }}
          >
            <Text variant="bodyStrong" style={{ width: 56 }}>
              {box.box}
            </Text>
            <Text style={{ flex: 1, minWidth: 120 }}>{box.label}</Text>
            {box.amount !== null ? (
              <AmountText value={box.amount} testID={`slip-box-${box.box}-amount`} />
            ) : (
              <Text testID={`slip-box-${box.box}-text`}>{box.text}</Text>
            )}
          </View>
        ))}
      </Card>
      {orgId && id ? (
        <PdfActions
          orgId={orgId}
          fileName={pdfFileName("slip", id)}
          available={data.pdf_available}
          fetchLink={fetchLink}
          title={`${title} ${data.tax_year}`}
          unavailableMessage={data.slip_type === "rl1" ? ts("rl1Note") : te("pdfUnavailable")}
          testID="slip-pdf"
        />
      ) : null}
    </ScrollView>
  );
}
