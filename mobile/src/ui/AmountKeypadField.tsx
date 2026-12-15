/**
 * AmountKeypadField (Y-01-T07): money entry in integer cents.
 *
 * - `entry="keypad"` (default): the field opens a sheet with a large amount and a keypad with
 *   automatic decimal; the separator key shows the language's mark ("," in fr-CA, "." in en-CA).
 * - `entry="keyboard"`: a text field on the phone's decimal keyboard; "12,50" and "12.50" are
 *   both accepted (fr-CA phones type a comma), unreadable text shows an error, never a guess.
 */
import { useEffect, useState } from "react";
import { Pressable, View } from "react-native";

import { formatMoney, spokenMoney } from "@/format";
import { useLocale, useT } from "@/i18n";
import { Text, TOUCH_TARGET, useTheme } from "@/theme";

import {
  applyAmountKey,
  centsToEntry,
  entryToCents,
  parseAmountInput,
  type AmountKey,
} from "./amountEntry";
import { Button } from "./Button";
import { Icon } from "./icons/Icon";
import { Sheet } from "./Sheet";
import { TextField } from "./TextField";

export interface AmountKeypadFieldProps {
  label: string;
  /** Integer cents, or null when empty. */
  value: number | null;
  onChange: (cents: number | null) => void;
  currency?: string;
  hint?: string;
  error?: string | null;
  /** Error text for unreadable typed input (keyboard mode). */
  invalidMessage?: string;
  entry?: "keypad" | "keyboard";
  disabled?: boolean;
  testID?: string;
}

const ROWS: AmountKey[][] = [
  ["1", "2", "3"],
  ["4", "5", "6"],
  ["7", "8", "9"],
  ["sep", "0", "back"],
];

export function AmountKeypadField(props: AmountKeypadFieldProps) {
  return props.entry === "keyboard" ? <KeyboardAmount {...props} /> : <KeypadAmount {...props} />;
}

function KeyboardAmount({
  label,
  value,
  onChange,
  hint,
  error,
  invalidMessage,
  disabled,
  testID,
}: AmountKeypadFieldProps) {
  const locale = useLocale();
  const [text, setText] = useState(() =>
    value === null ? "" : formatMoney({ cents: value }, locale).replace(/[^\d.,-]/g, ""),
  );
  const [invalid, setInvalid] = useState(false);
  return (
    <TextField
      label={label}
      value={text}
      testID={testID}
      hint={hint}
      error={error ?? (invalid ? (invalidMessage ?? null) : null)}
      disabled={disabled}
      keyboardType="decimal-pad"
      inputMode="decimal"
      autoCorrect={false}
      onChangeText={(next) => {
        setText(next);
        if (!next.trim()) {
          setInvalid(false);
          onChange(null);
          return;
        }
        const cents = parseAmountInput(next, locale);
        setInvalid(cents === null);
        if (cents !== null) onChange(cents);
      }}
    />
  );
}

function KeypadAmount({
  label,
  value,
  onChange,
  currency,
  hint,
  error,
  disabled = false,
  testID,
}: AmountKeypadFieldProps) {
  const theme = useTheme();
  const locale = useLocale();
  const t = useT("mobileUi.amountKeypad");
  const [open, setOpen] = useState(false);
  const [entry, setEntry] = useState(() => centsToEntry(value));
  useEffect(() => {
    if (!open) setEntry(centsToEntry(value));
  }, [open, value]);

  const shown = value === null ? null : formatMoney({ cents: value }, locale, { currency });
  const spoken =
    value === null ? t("enterAmount") : spokenMoney({ cents: value }, locale, { currency });
  const press = (key: AmountKey) => {
    const next = applyAmountKey(entry, key);
    setEntry(next);
    onChange(next === "" ? null : entryToCents(next));
  };
  const separator = locale === "fr-CA" ? "," : ".";
  const c = theme.colors;
  return (
    <View style={{ gap: theme.space["1"] }}>
      <Text variant="label">{label}</Text>
      <Pressable
        testID={testID}
        accessibilityRole="button"
        accessibilityLabel={`${label}, ${spoken}`}
        accessibilityHint={error ? `${error}` : (hint ?? t("enterAmount"))}
        accessibilityState={{ disabled }}
        disabled={disabled}
        onPress={() => setOpen(true)}
        style={{
          minHeight: TOUCH_TARGET,
          justifyContent: "center",
          paddingHorizontal: theme.space["3"],
          borderWidth: error ? 2 : 1,
          borderColor: error ? c.border.danger : c.border.strong,
          borderRadius: theme.radius.lg,
          backgroundColor: disabled ? c.surface.muted : c.surface.default,
        }}
      >
        <Text variant="amount" tone={shown ? "default" : "subtle"}>
          {shown ?? formatMoney("0", locale, { currency })}
        </Text>
      </Pressable>
      {error ? (
        <View style={{ flexDirection: "row", gap: theme.space["1"] }}>
          <Icon name="error" size={16} color={c.text.danger} />
          <Text variant="caption" tone="danger">
            {error}
          </Text>
        </View>
      ) : hint ? (
        <Text variant="caption" tone="muted">
          {hint}
        </Text>
      ) : null}
      <Sheet
        visible={open}
        onClose={() => setOpen(false)}
        title={label}
        testID={testID ? `${testID}-sheet` : undefined}
        footer={<Button label={t("done")} onPress={() => setOpen(false)} />}
      >
        <Text
          variant="amountLarge"
          align="center"
          accessibilityLiveRegion="polite"
          accessibilityLabel={spokenMoney({ cents: entryToCents(entry) }, locale, { currency })}
          testID={testID ? `${testID}-display` : undefined}
        >
          {formatMoney({ cents: entryToCents(entry) }, locale, { currency })}
        </Text>
        <View accessibilityLabel={t("keypad")} style={{ gap: theme.space["2"] }}>
          {ROWS.map((row) => (
            <View key={row.join()} style={{ flexDirection: "row", gap: theme.space["2"] }}>
              {row.map((key) => (
                <Pressable
                  key={key}
                  accessibilityRole="button"
                  accessibilityLabel={
                    key === "sep" ? t("decimal") : key === "back" ? t("delete") : key
                  }
                  onPress={() => press(key)}
                  testID={testID ? `${testID}-key-${key}` : undefined}
                  style={({ pressed }) => ({
                    flex: 1,
                    minHeight: 56,
                    alignItems: "center",
                    justifyContent: "center",
                    borderRadius: theme.radius.lg,
                    backgroundColor: pressed ? c.surface.muted : c.surface.subtle,
                  })}
                >
                  {key === "back" ? (
                    <Icon name="backspace" size={24} />
                  ) : (
                    <Text variant="title" accessibilityRole="none">
                      {key === "sep" ? separator : key}
                    </Text>
                  )}
                </Pressable>
              ))}
            </View>
          ))}
        </View>
      </Sheet>
    </View>
  );
}
