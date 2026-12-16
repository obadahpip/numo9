// Y-03-T06 / T07: one pay stub — take-home (net) pay, earnings, taxable benefits, deductions
// (CPP / CPP2 / EI or QPP / QPIP, federal / provincial or Québec tax, with the web's names), the
// year-to-date column, the employer's contributions (information: never taken from the pay), the
// deposit account (•••123) — and the PDF (save on the phone, open, share). Screenshots are
// blocked while it is open (useScreenCaptureBlock).
import { Stack, useLocalSearchParams } from "expo-router";
import { useCallback } from "react";
import { ScrollView, View } from "react-native";

import { QueryErrorView } from "@/errors";
import { useFormat } from "@/format";
import { useT } from "@/i18n";
import { useScreenCaptureBlock } from "@/privacy";
import { useApi } from "@/shell/api";
import { AmountText, Card, SkeletonList, StatusChip, Text, useTheme } from "@/ui";

import { fetchStubPdf, useEmployeeOrg, usePayStub, type PayStubDetail } from "./api";
import { PdfActions } from "./PdfActions";
import { pdfFileName } from "./pdfFiles";
import {
  EMPLOYER_CODES,
  STATUTORY_LABEL_KEYS,
  stubSections,
  type StubFigureRow,
  type StubSection,
} from "./stubFigures";

const SECTION_TITLE: Readonly<Record<StubSection["key"], string>> = {
  earnings: "earnings",
  benefits: "benefits",
  deductions: "deductions",
  reimbursements: "reimbursements",
  employer: "employer",
};

function useItemLabel() {
  const tp = useT("selfService.pay");
  const te = useT("mobileEmployee.stub");
  return (row: StubFigureRow) => {
    const statutory = STATUTORY_LABEL_KEYS[row.code];
    if (statutory) return tp(`code.${statutory}`);
    if ((EMPLOYER_CODES as readonly string[]).includes(row.code)) {
      return te(`employerCode.${row.code}`);
    }
    return row.label;
  };
}

/**
 * "2 × $50.00" / "2 × 50,00 $": hours or units and the rate in the person's language (the API sends
 * "2.00" and "50.0000"; up to 4 decimals are kept for a rate such as $23.4567). Intl formats the
 * decimal strings exactly (no binary floating point), as formatMoney does.
 */
export function quantityTimesRate(
  quantity: string,
  rate: string,
  locale: string,
): { quantity: string; rate: string } {
  const exact = (value: string) => value as unknown as number;
  return {
    quantity: new Intl.NumberFormat(locale, { maximumFractionDigits: 4 }).format(exact(quantity)),
    rate: new Intl.NumberFormat(locale, {
      style: "currency",
      currency: "CAD",
      minimumFractionDigits: 2,
      maximumFractionDigits: 4,
    }).format(exact(rate)),
  };
}

function FigureRow({ row, label }: { row: StubFigureRow; label: string }) {
  const theme = useTheme();
  const te = useT("mobileEmployee.stub");
  const tp = useT("selfService.pay");
  const f = useFormat();
  return (
    <View
      testID={`stub-item-${row.kind}-${row.code}`}
      style={{
        flexDirection: "row",
        flexWrap: "wrap",
        gap: theme.space["2"],
        paddingVertical: theme.space["2"],
      }}
    >
      <View style={{ flex: 1, minWidth: 140 }}>
        <Text>{label}</Text>
        {row.quantity && row.rate ? (
          <Text variant="caption" tone="muted">
            {tp("quantity", quantityTimesRate(row.quantity, row.rate, f.locale))}
          </Text>
        ) : null}
      </View>
      <View style={{ alignItems: "flex-end", minWidth: 96 }}>
        {row.amount ? (
          <AmountText value={row.amount} testID={`stub-amount-${row.kind}-${row.code}`} />
        ) : null}
        {row.ytd ? (
          <Text variant="caption" tone="muted">
            {te("ytdShort")}{" "}
            <AmountText
              variant="caption"
              tone="muted"
              value={row.ytd}
              testID={`stub-ytd-${row.kind}-${row.code}`}
            />
          </Text>
        ) : null}
      </View>
    </View>
  );
}

function Section({ section }: { section: StubSection }) {
  const theme = useTheme();
  const tp = useT("selfService.pay");
  const te = useT("mobileEmployee.stub");
  const label = useItemLabel();
  const title =
    section.key === "employer" ? te("employerTitle") : tp(SECTION_TITLE[section.key] as string);
  return (
    <Card testID={`stub-section-${section.key}`}>
      <View style={{ flexDirection: "row", justifyContent: "space-between" }}>
        <Text variant="subheading" accessibilityRole="header">
          {title}
        </Text>
        <Text variant="caption" tone="muted">
          {te("columns")}
        </Text>
      </View>
      {section.key === "employer" ? (
        <Text variant="caption" tone="muted" style={{ marginTop: theme.space["1"] }}>
          {te("employerNote")}
        </Text>
      ) : null}
      {section.rows.map((row) => (
        <FigureRow key={row.key} row={row} label={label(row)} />
      ))}
    </Card>
  );
}

function Totals({ stub }: { stub: PayStubDetail }) {
  const theme = useTheme();
  const tp = useT("selfService.pay");
  const te = useT("mobileEmployee.stub");
  const ytd = stub.year_to_date;
  const line = (labelText: string, current: string | null, total: string | null, id: string) => (
    <View
      testID={`stub-total-${id}`}
      style={{ flexDirection: "row", flexWrap: "wrap", paddingVertical: theme.space["1"] }}
    >
      <Text style={{ flex: 1, minWidth: 140 }}>{labelText}</Text>
      <View style={{ alignItems: "flex-end" }}>
        {current ? <AmountText value={current} testID={`stub-total-${id}-amount`} /> : null}
        {total ? (
          <Text variant="caption" tone="muted">
            {te("ytdShort")}{" "}
            <AmountText
              variant="caption"
              tone="muted"
              value={total}
              testID={`stub-total-${id}-ytd`}
            />
          </Text>
        ) : null}
      </View>
    </View>
  );
  return (
    <Card testID="stub-totals">
      <Text variant="subheading" accessibilityRole="header">
        {tp("yearToDate", { year: ytd.year })}
      </Text>
      {line(tp("gross"), stub.gross, ytd.gross, "gross")}
      {line(tp("totalDeductions"), stub.totals.deductions, ytd.deductions, "deductions")}
      {line(tp("netPay"), stub.net, ytd.net, "net")}
    </Card>
  );
}

export function PayStubDetailScreen() {
  useScreenCaptureBlock();
  const theme = useTheme();
  const tp = useT("selfService.pay");
  const { id } = useLocalSearchParams<{ id: string }>();
  const api = useApi();
  const { orgId, timeZone } = useEmployeeOrg();
  const f = useFormat(timeZone);
  const stub = usePayStub(id);
  const fetchLink = useCallback(
    () => fetchStubPdf(api, orgId as string, id as string, true),
    [api, orgId, id],
  );

  if (stub.isPending) {
    return (
      <View testID="stub-loading" style={{ padding: theme.space["4"] }}>
        <Card>
          <SkeletonList rows={6} />
        </Card>
      </View>
    );
  }
  if (stub.isError || !stub.data) {
    return (
      <QueryErrorView
        testID="stub-error"
        error={stub.error}
        org={orgId}
        onRetry={() => void stub.refetch()}
        retrying={stub.isFetching}
      />
    );
  }
  const data = stub.data;
  const date = f.date(data.pay_date, { style: "long" });
  return (
    <ScrollView
      testID="stub-detail"
      style={{ backgroundColor: theme.colors.surface.subtle }}
      contentContainerStyle={{ padding: theme.space["4"], gap: theme.space["4"] }}
    >
      <Stack.Screen options={{ title: tp("stubHeading", { date }) }} />
      <Card tone="accent" testID="stub-summary">
        <Text variant="label" tone="onAccent">
          {tp("takeHome")}
        </Text>
        {data.net ? (
          <AmountText variant="amountLarge" tone="onAccent" value={data.net} testID="stub-net" />
        ) : null}
        <Text variant="caption" tone="onAccent">
          {tp("netPay")}
        </Text>
        <Text tone="onAccent" style={{ marginTop: theme.space["2"] }}>
          {tp("stubHeading", { date })}
        </Text>
        {data.period_start && data.period_end ? (
          <Text variant="caption" tone="onAccent">
            {tp("period", {
              start: f.date(data.period_start, { style: "medium" }),
              end: f.date(data.period_end, { style: "medium" }),
              type: data.run_type_label,
              number: data.run_number,
            })}
          </Text>
        ) : null}
        <Text variant="caption" tone="onAccent" testID="stub-deposit">
          {data.deposit ? tp("depositedTo", { account: data.deposit }) : tp("paidByCheque")}
        </Text>
      </Card>
      {data.stub?.reissued ? (
        <View testID="stub-reissued" style={{ gap: theme.space["1"] }}>
          <StatusChip label={tp("corrected")} tone="info" />
          <Text tone="muted">
            {tp("reissued", { version: data.stub.version, reason: data.stub.reason })}
          </Text>
        </View>
      ) : null}
      {stubSections(data).map((section) => (
        <Section key={section.key} section={section} />
      ))}
      <Totals stub={data} />
      {orgId && id ? (
        <PdfActions
          orgId={orgId}
          fileName={pdfFileName("pay-stub", id, data.stub?.version)}
          available={data.pdf_available}
          fetchLink={fetchLink}
          title={tp("stubHeading", { date })}
          unavailableMessage={tp("downloadFailed")}
          testID="stub-pdf"
        />
      ) : null}
    </ScrollView>
  );
}
