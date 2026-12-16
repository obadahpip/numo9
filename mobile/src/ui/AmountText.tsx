/**
 * AmountText (Y-01-T06): money in the user's language, identical to the web
 * ("$1,017.00" / "1 017,00 $"), with a spoken accessibility label
 * ("one thousand seventeen dollars"). Negatives keep their minus sign (never colour alone).
 *
 * Privacy (Y-01-T29): `masked` hides the figure (dots, read "Amount hidden"). Left unset, it
 * follows Privacy mode (`usePrivacyMode()`), so every screen is masked with nothing extra; then
 * a long press (or the screen reader's "Show amount" action) reveals this one amount for
 * REVEAL_MS. `masked={true}` always hides (lock screen), `masked={false}` never does.
 */
import { useEffect, useState } from "react";
import { Pressable } from "react-native";

import { useT } from "@/i18n";
import {
  useFormat,
  isNegativeMoney,
  isZeroMoney,
  type FormatMoneyOptions,
  type MoneyValue,
} from "@/format";
import { usePrivacyMode } from "@/privacy/context";
import { Text, type TextProps, type TextTone } from "@/theme";

/** How long a long-pressed amount stays visible in Privacy mode. */
export const REVEAL_MS = 10_000;

export interface AmountTextProps extends Omit<TextProps, "children" | "tone"> {
  value: MoneyValue;
  currency?: string;
  sign?: FormatMoneyOptions["sign"];
  accounting?: boolean;
  /** Colour by sign (negative → danger, positive → success) in addition to the sign itself. */
  toneBySign?: boolean;
  tone?: TextTone;
  /** Hide the figure: true always, false never, unset = follow Privacy mode. */
  masked?: boolean;
}

export function AmountText({
  value,
  currency,
  sign,
  accounting,
  toneBySign = false,
  tone,
  masked,
  variant = "amount",
  accessibilityLabel,
  ...rest
}: AmountTextProps) {
  const f = useFormat();
  const t = useT("mobileUi.amount");
  const tp = useT("mobilePlatform.privacy");
  const { privacyMode } = usePrivacyMode();
  const [revealed, setRevealed] = useState(false);
  const byPrivacyMode = masked === undefined && privacyMode;

  useEffect(() => {
    if (!revealed) return;
    const timer = setTimeout(() => setRevealed(false), REVEAL_MS);
    return () => clearTimeout(timer);
  }, [revealed]);

  if (masked === true || (byPrivacyMode && !revealed)) {
    if (!byPrivacyMode) {
      return (
        <Text {...rest} variant={variant} tone={tone ?? "muted"} accessibilityLabel={t("hidden")}>
          {t("masked")}
        </Text>
      );
    }
    return (
      <Pressable
        accessible
        accessibilityRole="text"
        accessibilityLabel={t("hidden")}
        accessibilityHint={tp("revealHint")}
        accessibilityActions={[{ name: "longpress", label: tp("reveal") }]}
        onAccessibilityAction={(event) => {
          if (event.nativeEvent.actionName === "longpress") setRevealed(true);
        }}
        onLongPress={() => setRevealed(true)}
        hitSlop={8}
      >
        <Text {...rest} variant={variant} tone={tone ?? "muted"} importantForAccessibility="no">
          {t("masked")}
        </Text>
      </Pressable>
    );
  }
  const text = f.money(value, { currency, sign, accounting });
  const signTone: TextTone | undefined = toneBySign
    ? isNegativeMoney(value)
      ? "danger"
      : isZeroMoney(value)
        ? undefined
        : "success"
    : undefined;
  return (
    <Text
      {...rest}
      variant={variant}
      tone={tone ?? signTone ?? "default"}
      accessibilityLabel={accessibilityLabel ?? f.spokenMoney(value, { currency, sign })}
    >
      {text}
    </Text>
  );
}
