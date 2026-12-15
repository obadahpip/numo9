/**
 * Picker (Y-01-T07): a field that opens a sheet of options; searchable (accent- and typo-
 * tolerant, see search.ts) when there are more than 7 options or `searchable` is set.
 * Options are radio buttons for screen readers; choosing one closes the sheet.
 */
import { useMemo, useState } from "react";
import { Pressable, View } from "react-native";

import { useT } from "@/i18n";
import { Text, TOUCH_TARGET, useTheme } from "@/theme";

import { Icon } from "./icons/Icon";
import { searchItems } from "./search";
import { SearchField } from "./SearchField";
import { Sheet } from "./Sheet";

export interface PickerOption<V extends string = string> {
  value: V;
  label: string;
  description?: string;
  /** Extra words that find it (codes, synonyms). */
  keywords?: readonly string[];
}

export interface PickerProps<V extends string = string> {
  label: string;
  options: readonly PickerOption<V>[];
  value: V | null;
  onChange: (value: V) => void;
  placeholder?: string;
  /** Default: more than 7 options. */
  searchable?: boolean;
  hint?: string;
  error?: string | null;
  disabled?: boolean;
  testID?: string;
}

export const SEARCH_THRESHOLD = 7;

export function Picker<V extends string = string>({
  label,
  options,
  value,
  onChange,
  placeholder,
  searchable,
  hint,
  error,
  disabled = false,
  testID,
}: PickerProps<V>) {
  const theme = useTheme();
  const t = useT("mobileUi.picker");
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const selected = options.find((o) => o.value === value) ?? null;
  const withSearch = searchable ?? options.length > SEARCH_THRESHOLD;
  const results = useMemo(() => searchItems(options, query), [options, query]);
  const c = theme.colors;
  const close = () => {
    setOpen(false);
    setQuery("");
  };
  return (
    <View style={{ gap: theme.space["1"] }}>
      <Text variant="label">{label}</Text>
      <Pressable
        testID={testID}
        accessibilityRole="button"
        accessibilityLabel={`${label}, ${selected?.label ?? placeholder ?? t("choose")}`}
        accessibilityHint={error ?? hint}
        accessibilityState={{ disabled, expanded: open }}
        disabled={disabled}
        onPress={() => setOpen(true)}
        style={{
          minHeight: TOUCH_TARGET,
          flexDirection: "row",
          alignItems: "center",
          gap: theme.space["2"],
          paddingHorizontal: theme.space["3"],
          borderWidth: error ? 2 : 1,
          borderColor: error ? c.border.danger : c.border.strong,
          borderRadius: theme.radius.lg,
          backgroundColor: disabled ? c.surface.muted : c.surface.default,
        }}
      >
        <View style={{ flex: 1 }}>
          <Text tone={selected ? "default" : "subtle"}>
            {selected?.label ?? placeholder ?? t("choose")}
          </Text>
        </View>
        <Icon name="chevronDown" color={c.text.muted} />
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
        onClose={close}
        title={label}
        testID={testID ? `${testID}-sheet` : undefined}
      >
        {withSearch ? (
          <SearchField
            value={query}
            onChangeText={setQuery}
            label={t("search")}
            autoFocus
            testID={testID ? `${testID}-search` : undefined}
          />
        ) : null}
        <View accessibilityRole="radiogroup" accessibilityLabel={label}>
          {results.map((option) => {
            const isSelected = option.value === value;
            return (
              <Pressable
                key={option.value}
                accessibilityRole="radio"
                accessibilityLabel={
                  option.description ? `${option.label}, ${option.description}` : option.label
                }
                accessibilityState={{ checked: isSelected }}
                onPress={() => {
                  onChange(option.value);
                  close();
                }}
                style={({ pressed }) => ({
                  minHeight: TOUCH_TARGET,
                  flexDirection: "row",
                  alignItems: "center",
                  gap: theme.space["3"],
                  paddingVertical: theme.space["2"],
                  borderBottomWidth: 1,
                  borderBottomColor: c.border.default,
                  opacity: pressed ? 0.7 : 1,
                })}
              >
                <View style={{ flex: 1, gap: theme.space["0-5"] }}>
                  <Text variant={isSelected ? "bodyStrong" : "body"}>{option.label}</Text>
                  {option.description ? (
                    <Text variant="caption" tone="muted">
                      {option.description}
                    </Text>
                  ) : null}
                </View>
                {isSelected ? <Icon name="check" color={c.text.default} /> : null}
              </Pressable>
            );
          })}
          {results.length === 0 ? (
            <Text tone="muted" accessibilityLiveRegion="polite">
              {t("noResults", { query })}
            </Text>
          ) : null}
        </View>
      </Sheet>
    </View>
  );
}
