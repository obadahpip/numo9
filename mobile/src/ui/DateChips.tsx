/**
 * DateChips (Y-01-T07): "Today · Yesterday · Pick a date" — the fastest way to date a receipt,
 * a spend or a leave day. "Today" is today in the ORGANISATION's time zone. A picked date
 * replaces the third chip's text ("26 Oct 2026"). Radio buttons for screen readers.
 */
import { useState } from "react";
import { Pressable, View } from "react-native";

import { addDays, formatDate, todayIn, type IsoDate } from "@/format";
import { useLocale, useT } from "@/i18n";
import { Text, TOUCH_TARGET, useTheme } from "@/theme";

import { DatePicker } from "./DatePicker";
import { Icon } from "./icons/Icon";

export interface DateChipsProps {
  label: string;
  value: IsoDate | null;
  onChange: (date: IsoDate) => void;
  /** The organisation's time zone (default America/Toronto). */
  timeZone?: string;
  min?: IsoDate;
  max?: IsoDate;
  /** For tests: the current instant. */
  now?: Date;
  testID?: string;
}

export function DateChips({
  label,
  value,
  onChange,
  timeZone,
  min,
  max,
  now,
  testID,
}: DateChipsProps) {
  const theme = useTheme();
  const locale = useLocale();
  const t = useT("mobileUi.dateChips");
  const [picking, setPicking] = useState(false);
  const today = todayIn(timeZone, now ?? new Date());
  const yesterday = addDays(today, -1);
  const custom = value && value !== today && value !== yesterday ? value : null;
  const inRange = (d: IsoDate) => (!min || d >= min) && (!max || d <= max);
  const chips = [
    { key: "today", text: t("today"), date: today as IsoDate | null, selected: value === today },
    {
      key: "yesterday",
      text: t("yesterday"),
      date: yesterday as IsoDate | null,
      selected: value === yesterday,
    },
    {
      key: "pick",
      text: custom ? formatDate(custom, locale) : t("pick"),
      date: null,
      selected: !!custom,
    },
  ];
  const c = theme.colors;
  return (
    <View style={{ gap: theme.space["1"] }}>
      <Text variant="label">{label}</Text>
      <View
        accessibilityRole="radiogroup"
        accessibilityLabel={label}
        style={{ flexDirection: "row", flexWrap: "wrap", gap: theme.space["2"] }}
      >
        {chips.map((chip) => {
          const disabled = chip.date !== null && !inRange(chip.date);
          return (
            <Pressable
              key={chip.key}
              testID={testID ? `${testID}-${chip.key}` : undefined}
              accessibilityRole="radio"
              accessibilityLabel={
                chip.key === "pick" && custom
                  ? `${chip.text}, ${formatDate(custom, locale, { style: "long" })}`
                  : chip.text
              }
              accessibilityHint={
                chip.key === "pick" ? (custom ? t("change") : undefined) : undefined
              }
              accessibilityState={{ checked: chip.selected, disabled }}
              disabled={disabled}
              onPress={() => (chip.date ? onChange(chip.date) : setPicking(true))}
              style={{
                minHeight: TOUCH_TARGET,
                flexDirection: "row",
                alignItems: "center",
                gap: theme.space["1"],
                paddingHorizontal: theme.space["4"],
                borderRadius: theme.radius.full,
                borderWidth: 1,
                borderColor: chip.selected ? c.text.default : c.border.strong,
                backgroundColor: chip.selected ? c.surface.inverse : c.surface.default,
              }}
            >
              {chip.key === "pick" ? (
                <Icon
                  name="calendar"
                  size={18}
                  color={chip.selected ? c.text.inverse : c.text.default}
                />
              ) : chip.selected ? (
                <Icon name="check" size={18} color={c.text.inverse} />
              ) : null}
              <Text
                variant="label"
                style={{
                  color: chip.selected
                    ? c.text.inverse
                    : disabled
                      ? c.text.disabled
                      : c.text.default,
                }}
              >
                {chip.text}
              </Text>
            </Pressable>
          );
        })}
      </View>
      <DatePicker
        visible={picking}
        value={value}
        today={today}
        min={min}
        max={max}
        onChange={onChange}
        onClose={() => setPicking(false)}
        testID={testID ? `${testID}-picker` : undefined}
      />
    </View>
  );
}
