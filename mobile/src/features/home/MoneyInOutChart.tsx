// Y-02-T06: the Money in / out chart — an original drawing with react-native-svg: per month two
// bars side by side (in = filled, out = outlined + hatched, so the series never depend on colour
// alone), the months under them. Every month is a button whose accessibility label is the
// summary a screen reader reads ("October: in $12,400.00, out $9,100.00"); a tap selects the
// month and the detail under the chart shows its in, out and net. An organisation with no
// activity draws empty bars and says "$0.00" — never "—" or "k".
import { useState } from "react";
import { Pressable, View } from "react-native";
import Svg, { Defs, Line, Path, Pattern, Rect } from "react-native-svg";

import type { Schema } from "@/api";
import { toCents, useFormat } from "@/format";
import { useT } from "@/i18n";
import { usePrivacyMode } from "@/privacy";
import { AmountText, Text, useTheme } from "@/ui";

type Month = Schema<"MobileMoneyMonth">;

export const CHART_HEIGHT = 120;
const BAR_WIDTH = 12;
const BAR_GAP = 4;

/** "2026-10" → "October" / "octobre" (long) or "Oct" / "oct." (short), in the app's language. */
export function monthName(month: string, locale: string, style: "long" | "short" = "long") {
  const [year, mm] = month.split("-").map(Number);
  if (!year || !mm) return month;
  return new Intl.DateTimeFormat(locale, { month: style, timeZone: "UTC" }).format(
    new Date(Date.UTC(year, mm - 1, 15)),
  );
}

/** Bar height in points for a decimal amount against the largest of the chart. */
export function barHeight(amount: string, maxCents: number, height = CHART_HEIGHT): number {
  const cents = Math.abs(toCents(amount));
  if (maxCents <= 0 || cents === 0) return 0;
  return Math.max(2, Math.round((cents / maxCents) * height));
}

export function MoneyInOutChart({ months }: { months: readonly Month[] }) {
  const theme = useTheme();
  const f = useFormat();
  const t = useT("mobileHome.money");
  const tAmount = useT("mobileUi.amount");
  const { privacyMode } = usePrivacyMode();
  const [selected, setSelected] = useState<string | null>(null);
  const maxCents = months.reduce(
    (max, m) => Math.max(max, Math.abs(toCents(m.in)), Math.abs(toCents(m.out))),
    0,
  );
  const money = (value: string) => (privacyMode ? tAmount("hidden") : f.money(value));
  const summary = (m: Month) =>
    t("monthSummary", {
      month: monthName(m.month, f.locale),
      in: money(m.in),
      out: money(m.out),
    });
  const current = months.find((m) => m.month === selected) ?? null;
  const inColour = theme.colors.text.default;
  const outColour = theme.colors.text.muted;

  return (
    <View style={{ gap: theme.space["3"] }}>
      <View
        testID="money-chart"
        style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "flex-end" }}
      >
        {months.map((m) => {
          const inH = barHeight(m.in, maxCents);
          const outH = barHeight(m.out, maxCents);
          const active = m.month === selected;
          return (
            <Pressable
              key={m.month}
              testID={`money-month-${m.month}`}
              accessibilityRole="button"
              accessibilityLabel={summary(m)}
              accessibilityHint={t("monthHint")}
              accessibilityState={{ selected: active }}
              onPress={() => setSelected(active ? null : m.month)}
              style={{
                alignItems: "center",
                minWidth: 44,
                minHeight: 44,
                paddingVertical: theme.space["1"],
                borderRadius: theme.radius.md,
                backgroundColor: active ? theme.colors.surface.accentSubtle : "transparent",
              }}
            >
              <Svg
                width={BAR_WIDTH * 2 + BAR_GAP}
                height={CHART_HEIGHT}
                accessibilityElementsHidden
                importantForAccessibility="no-hide-descendants"
              >
                <Defs>
                  <Pattern
                    id={`hatch-${m.month}`}
                    patternUnits="userSpaceOnUse"
                    width={4}
                    height={4}
                  >
                    <Path d="M0,4 L4,0" stroke={outColour} strokeWidth={1} />
                  </Pattern>
                </Defs>
                <Line
                  x1={0}
                  x2={BAR_WIDTH * 2 + BAR_GAP}
                  y1={CHART_HEIGHT - 0.5}
                  y2={CHART_HEIGHT - 0.5}
                  stroke={theme.colors.border.default}
                  strokeWidth={1}
                />
                {inH > 0 ? (
                  <Rect
                    x={0}
                    y={CHART_HEIGHT - inH}
                    width={BAR_WIDTH}
                    height={inH}
                    rx={2}
                    fill={inColour}
                  />
                ) : null}
                {outH > 0 ? (
                  <Rect
                    x={BAR_WIDTH + BAR_GAP + 0.5}
                    y={CHART_HEIGHT - outH + 0.5}
                    width={BAR_WIDTH - 1}
                    height={outH - 1}
                    rx={2}
                    fill={`url(#hatch-${m.month})`}
                    stroke={outColour}
                    strokeWidth={1}
                  />
                ) : null}
              </Svg>
              <Text variant="caption" tone={active ? "default" : "muted"}>
                {monthName(m.month, f.locale, "short")}
              </Text>
            </Pressable>
          );
        })}
      </View>
      <View
        style={{ flexDirection: "row", gap: theme.space["4"] }}
        accessibilityElementsHidden
        importantForAccessibility="no-hide-descendants"
      >
        <Legend label={t("in")} filled colour={inColour} />
        <Legend label={t("out")} filled={false} colour={outColour} />
      </View>
      {current ? (
        <View
          testID="money-detail"
          accessible
          accessibilityLiveRegion="polite"
          accessibilityLabel={t("detailLabel", {
            month: monthName(current.month, f.locale),
            in: money(current.in),
            out: money(current.out),
            net: money(current.net),
          })}
          style={{
            gap: theme.space["1"],
            padding: theme.space["3"],
            borderRadius: theme.radius.lg,
            backgroundColor: theme.colors.surface.subtle,
          }}
        >
          <Text variant="bodyStrong">
            {t("detailTitle", {
              month: monthName(current.month, f.locale),
              year: current.month.slice(0, 4),
            })}
          </Text>
          <DetailRow label={t("in")} value={current.in} />
          <DetailRow label={t("out")} value={current.out} />
          <DetailRow label={t("net")} value={current.net} toneBySign />
        </View>
      ) : null}
    </View>
  );
}

function Legend({ label, filled, colour }: { label: string; filled: boolean; colour: string }) {
  const theme = useTheme();
  return (
    <View style={{ flexDirection: "row", alignItems: "center", gap: theme.space["1"] }}>
      <View
        style={{
          width: 12,
          height: 12,
          borderRadius: 2,
          borderWidth: 1,
          borderColor: colour,
          backgroundColor: filled ? colour : "transparent",
        }}
      />
      <Text variant="caption" tone="muted">
        {label}
      </Text>
    </View>
  );
}

function DetailRow({
  label,
  value,
  toneBySign,
}: {
  label: string;
  value: string;
  toneBySign?: boolean;
}) {
  return (
    <View style={{ flexDirection: "row", justifyContent: "space-between" }}>
      <Text tone="muted">{label}</Text>
      <AmountText value={value} toneBySign={toneBySign} />
    </View>
  );
}
