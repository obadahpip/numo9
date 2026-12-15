/**
 * AmountText (Y-01-T06): money in the user's language, identical to the web
 * ("$1,017.00" / "1 017,00 $"), with a spoken accessibility label
 * ("one thousand seventeen dollars"). Negatives keep their minus sign (never colour alone);
 * `masked` hides the figure for privacy mode (label "Amount hidden").
 */
import { useT } from "@/i18n";
import {
  useFormat,
  isNegativeMoney,
  isZeroMoney,
  type FormatMoneyOptions,
  type MoneyValue,
} from "@/format";
import { Text, type TextProps, type TextTone } from "@/theme";

export interface AmountTextProps extends Omit<TextProps, "children" | "tone"> {
  value: MoneyValue;
  currency?: string;
  sign?: FormatMoneyOptions["sign"];
  accounting?: boolean;
  /** Colour by sign (negative → danger, positive → success) in addition to the sign itself. */
  toneBySign?: boolean;
  tone?: TextTone;
  /** Privacy mode: show dots, announce "Amount hidden". */
  masked?: boolean;
}

export function AmountText({
  value,
  currency,
  sign,
  accounting,
  toneBySign = false,
  tone,
  masked = false,
  variant = "amount",
  accessibilityLabel,
  ...rest
}: AmountTextProps) {
  const f = useFormat();
  const t = useT("mobileUi.amount");
  if (masked) {
    return (
      <Text {...rest} variant={variant} tone={tone ?? "muted"} accessibilityLabel={t("hidden")}>
        {t("masked")}
      </Text>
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
