/**
 * DatePicker (Y-01-T07): an accessible month calendar in a sheet (no extra dependency).
 * Weeks start on Sunday (Canada). Each day is a ≥ 44 pt button announced with its full date
 * ("Monday, October 26, 2026"); days outside min/max are disabled; tapping a day picks it.
 */
import { useMemo, useState } from "react";
import { Pressable, View } from "react-native";

import { addDays, formatDate, type IsoDate } from "@/format";
import { useLocale, useT, type MobileLocale } from "@/i18n";
import { Text, TOUCH_TARGET, useTheme } from "@/theme";

import { Button } from "./Button";
import { IconButton } from "./IconButton";
import { Sheet } from "./Sheet";

export interface DatePickerProps {
  visible: boolean;
  value: IsoDate | null;
  onChange: (date: IsoDate) => void;
  onClose: () => void;
  /** Today in the organisation's time zone (marks the day, opens on its month). */
  today: IsoDate;
  min?: IsoDate;
  max?: IsoDate;
  title?: string;
  testID?: string;
}

const pad = (n: number) => String(n).padStart(2, "0");
const monthStart = (iso: IsoDate) => `${iso.slice(0, 7)}-01`;

function shiftMonth(first: IsoDate, months: number): IsoDate {
  const y = Number(first.slice(0, 4));
  const m = Number(first.slice(5, 7)) - 1 + months;
  const year = y + Math.floor(m / 12);
  return `${year}-${pad((((m % 12) + 12) % 12) + 1)}-01`;
}

/** The 6×7 (or fewer) weeks of a month; null = padding day of the previous/next month. */
export function monthGrid(first: IsoDate): (IsoDate | null)[][] {
  const start = new Date(`${first}T00:00:00Z`);
  const lead = start.getUTCDay();
  const days = new Date(Date.UTC(start.getUTCFullYear(), start.getUTCMonth() + 1, 0)).getUTCDate();
  const cells: (IsoDate | null)[] = [
    ...Array.from({ length: lead }, () => null),
    ...Array.from({ length: days }, (_, i) => addDays(first, i)),
  ];
  while (cells.length % 7) cells.push(null);
  return Array.from({ length: cells.length / 7 }, (_, w) => cells.slice(w * 7, w * 7 + 7));
}

function monthTitle(first: IsoDate, locale: MobileLocale): string {
  const text = new Intl.DateTimeFormat(locale, {
    month: "long",
    year: "numeric",
    timeZone: "UTC",
  }).format(new Date(`${first}T00:00:00Z`));
  return text.charAt(0).toUpperCase() + text.slice(1);
}

function weekdayNames(locale: MobileLocale): { short: string; long: string }[] {
  // 2026-11-01 is a Sunday.
  return Array.from({ length: 7 }, (_, i) => {
    const d = new Date(Date.UTC(2026, 10, 1 + i));
    const fmt = (weekday: "narrow" | "long") =>
      new Intl.DateTimeFormat(locale, { weekday, timeZone: "UTC" }).format(d);
    return { short: fmt("narrow"), long: fmt("long") };
  });
}

function spokenDay(iso: IsoDate, locale: MobileLocale): string {
  const weekday = new Intl.DateTimeFormat(locale, { weekday: "long", timeZone: "UTC" }).format(
    new Date(`${iso}T00:00:00Z`),
  );
  return `${weekday}, ${formatDate(iso, locale, { style: "long" })}`;
}

export function DatePicker({
  visible,
  value,
  onChange,
  onClose,
  today,
  min,
  max,
  title,
  testID,
}: DatePickerProps) {
  const theme = useTheme();
  const locale = useLocale();
  const t = useT("mobileUi.datePicker");
  const [month, setMonth] = useState(() => monthStart(value ?? today));
  // Re-centre on the selected date each time the picker opens (state adjusted during render,
  // not in an effect, so no extra render pass).
  const [wasVisible, setWasVisible] = useState(visible);
  if (visible !== wasVisible) {
    setWasVisible(visible);
    if (visible) setMonth(monthStart(value ?? today));
  }
  const weeks = useMemo(() => monthGrid(month), [month]);
  const weekdays = useMemo(() => weekdayNames(locale), [locale]);
  const c = theme.colors;
  const prevDisabled = !!min && shiftMonth(month, -1) < monthStart(min);
  const nextDisabled = !!max && shiftMonth(month, 1) > max;
  return (
    <Sheet
      visible={visible}
      onClose={onClose}
      title={title ?? t("title")}
      testID={testID}
      footer={<Button label={t("cancel")} variant="secondary" onPress={onClose} />}
    >
      <View style={{ flexDirection: "row", alignItems: "center" }}>
        <IconButton
          icon="chevronLeft"
          accessibilityLabel={t("previousMonth")}
          disabled={prevDisabled}
          onPress={() => setMonth(shiftMonth(month, -1))}
        />
        <View style={{ flex: 1 }}>
          <Text
            variant="subheading"
            align="center"
            accessibilityLiveRegion="polite"
            testID={testID ? `${testID}-month` : undefined}
          >
            {monthTitle(month, locale)}
          </Text>
        </View>
        <IconButton
          icon="chevronRight"
          accessibilityLabel={t("nextMonth")}
          disabled={nextDisabled}
          onPress={() => setMonth(shiftMonth(month, 1))}
        />
      </View>
      <View
        style={{ flexDirection: "row" }}
        accessibilityElementsHidden
        importantForAccessibility="no-hide-descendants"
      >
        {weekdays.map((day) => (
          <View key={day.long} style={{ flex: 1, alignItems: "center" }}>
            <Text variant="caption" tone="muted">
              {day.short}
            </Text>
          </View>
        ))}
      </View>
      {weeks.map((week, w) => (
        <View key={`${month}-${w}`} style={{ flexDirection: "row" }}>
          {week.map((day, i) => {
            if (!day) return <View key={`pad-${i}`} style={{ flex: 1, minHeight: TOUCH_TARGET }} />;
            const selected = day === value;
            const isToday = day === today;
            const outOfRange = (!!min && day < min) || (!!max && day > max);
            return (
              <Pressable
                key={day}
                accessibilityRole="button"
                accessibilityLabel={spokenDay(day, locale)}
                accessibilityHint={outOfRange ? t("outOfRange") : undefined}
                accessibilityState={{ selected, disabled: outOfRange }}
                disabled={outOfRange}
                onPress={() => {
                  onChange(day);
                  onClose();
                }}
                testID={testID ? `${testID}-day-${day}` : undefined}
                style={{
                  flex: 1,
                  minHeight: TOUCH_TARGET,
                  minWidth: TOUCH_TARGET,
                  alignItems: "center",
                  justifyContent: "center",
                  borderRadius: theme.radius.full,
                  backgroundColor: selected ? c.surface.inverse : "transparent",
                  borderWidth: isToday && !selected ? 1 : 0,
                  borderColor: c.border.strong,
                }}
              >
                <Text
                  variant={isToday ? "bodyStrong" : "body"}
                  style={{
                    color: selected
                      ? c.text.inverse
                      : outOfRange
                        ? c.text.disabled
                        : c.text.default,
                  }}
                >
                  {String(Number(day.slice(8)))}
                </Text>
              </Pressable>
            );
          })}
        </View>
      ))}
    </Sheet>
  );
}
