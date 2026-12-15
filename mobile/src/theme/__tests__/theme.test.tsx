import { screen } from "@testing-library/react-native";
import * as RN from "react-native";
import { StyleSheet, View } from "react-native";

import { renderWithProviders } from "@/test/render";

import { Text, ThemeProvider, colors, scaled, useTheme, typeScale } from "..";

function SchemeProbe() {
  const theme = useTheme();
  return (
    <View testID="probe" style={{ backgroundColor: theme.colors.surface.default }}>
      <Text>{`${theme.scheme}|${theme.fontScale}|${theme.largeText}`}</Text>
    </View>
  );
}

const flat = (style: unknown) => StyleSheet.flatten(style as never) as Record<string, unknown>;

afterEach(() => jest.restoreAllMocks());

test("light/dark follows the phone unless overridden", async () => {
  jest.spyOn(RN, "useColorScheme").mockReturnValue("dark");
  const { rerender } = await renderWithProviders(<SchemeProbe />, { wrappers: [] });
  // renderWithProviders pins light; a bare provider follows the phone.
  expect(screen.getByText(/^light\|/)).toBeTruthy();
  await rerender(
    <ThemeProvider>
      <SchemeProbe />
    </ThemeProvider>,
  );
  expect(screen.getByText(/^dark\|/)).toBeTruthy();
  expect(flat(screen.getByTestId("probe").props.style).backgroundColor).toBe(
    colors.dark.surface.default,
  );
});

test("text size follows the phone's font scale, clamped to 1…2", async () => {
  jest.spyOn(RN, "useWindowDimensions").mockReturnValue({
    width: 390,
    height: 844,
    scale: 3,
    fontScale: 3.1,
  });
  const { rerender } = await renderWithProviders(<SchemeProbe />);
  await rerender(
    <ThemeProvider>
      <SchemeProbe />
    </ThemeProvider>,
  );
  expect(screen.getByText(/\|2\|true$/)).toBeTruthy();
  expect(scaled(20, 1.5)).toBe(30);
  expect(scaled(20, 3)).toBe(40);
  expect(scaled(20, 0.8)).toBe(20);
});

const LONG_FR =
  "Cette facture est datée dans une période de TPS/TVH que vous avez déjà produite (juil.–sept. 2026).";

describe.each([1, 1.5, 2])("Text at %s× font scale", (fontScale) => {
  test("scales with the phone, max multiplier 2.0, never truncates", async () => {
    await renderWithProviders(
      <>
        <Text variant="title">Factures</Text>
        <Text variant="body">{LONG_FR}</Text>
        <Text variant="amount" maxFontSizeMultiplier={5}>
          1 017,00 $
        </Text>
      </>,
      { locale: "fr-CA", fontScale },
    );
    for (const text of [screen.getByText("Factures"), screen.getByText(LONG_FR)]) {
      expect(text.props.allowFontScaling).toBe(true);
      expect(text.props.maxFontSizeMultiplier).toBe(2);
      expect(text.props.numberOfLines).toBeUndefined();
      expect(text.props.ellipsizeMode).toBeUndefined();
      const style = flat(text.props.style);
      expect(style.height).toBeUndefined();
      expect(style.maxHeight).toBeUndefined();
      expect(style.flexShrink).toBe(1);
    }
    // A screen cannot raise the cap beyond 200 %.
    expect(screen.getByText("1 017,00 $").props.maxFontSizeMultiplier).toBe(2);
    expect(flat(screen.getByText("1 017,00 $").props.style).fontVariant).toEqual(["tabular-nums"]);
    // Base sizes come from the A-10 scale; the OS multiplies them by the font scale.
    expect(flat(screen.getByText("Factures").props.style).fontSize).toBe(typeScale["2xl"].fontSize);
    expect(screen.getByText(LONG_FR)).toHaveTextContent(LONG_FR);
  });
});

test("headings are announced as headers; tones use semantic colours", async () => {
  await renderWithProviders(
    <>
      <Text variant="heading">Invoices</Text>
      <Text tone="danger">Overdue</Text>
    </>,
    { colorScheme: "dark" },
  );
  expect(screen.getByRole("header", { name: "Invoices" })).toBeTruthy();
  expect(flat(screen.getByText("Overdue").props.style).color).toBe(colors.dark.text.danger);
});
