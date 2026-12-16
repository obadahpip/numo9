/**
 * ThemeProvider (Y-01-T05): light/dark follows the phone (`useColorScheme`), text size follows
 * the phone's font size (`useWindowDimensions().fontScale`, Dynamic Type / Android font size).
 * `colorScheme` / `fontScale` props override both (tests, previews, a future in-app setting).
 */
import { createContext, useContext, useMemo, type ReactNode } from "react";
import { StyleSheet, useColorScheme, useWindowDimensions } from "react-native";

import { makeTheme, type Theme } from "./theme";
import type { ColorScheme } from "./tokens";

const ThemeContext = createContext<Theme | null>(null);

export interface ThemeProviderProps {
  children: ReactNode;
  colorScheme?: ColorScheme;
  fontScale?: number;
}

export function ThemeProvider({ children, colorScheme, fontScale }: ThemeProviderProps) {
  const phoneScheme = useColorScheme();
  const window = useWindowDimensions();
  const scheme: ColorScheme = colorScheme ?? (phoneScheme === "dark" ? "dark" : "light");
  const scale = fontScale ?? window.fontScale;
  const theme = useMemo(() => makeTheme(scheme, scale), [scheme, scale]);
  return <ThemeContext.Provider value={theme}>{children}</ThemeContext.Provider>;
}

/** The current theme; outside a provider: light at 100 % (so leaf components never crash). */
export function useTheme(): Theme {
  return useContext(ThemeContext) ?? FALLBACK;
}

const FALLBACK = makeTheme("light", 1);

/** `StyleSheet.create(factory(theme))`, recomputed only when the theme changes. */
type Styles = Parameters<typeof StyleSheet.create>[0];

export function useThemedStyles<T extends Styles>(factory: (theme: Theme) => T): Readonly<T> {
  const theme = useTheme();
  // eslint-disable-next-line react-hooks/exhaustive-deps -- factories are module-level constants
  return useMemo(() => StyleSheet.create(factory(theme)), [theme]);
}
