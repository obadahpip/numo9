/**
 * Test helper (Y-01-T10…T08): render inside the app's providers.
 *
 *   await renderWithProviders(<Screen />, { locale: "fr-CA" });
 *
 * Composable: pass `wrappers` (outermost first) for extra providers a test needs, or extend
 * `AppTestProviders` here when a new app-wide provider (query client, auth…) is added.
 */
import { QueryClientProvider, type QueryClient } from "@tanstack/react-query";
import { render, type RenderOptions } from "@testing-library/react-native";
import { useState, type ComponentType, type ReactElement, type ReactNode } from "react";

import { I18nProvider, type I18nInstance, type MobileLocale } from "@/i18n";
import { ThemeProvider, type ColorScheme } from "@/theme";

import { createTestQueryClient } from "./query";

export type TestWrapper = ComponentType<{ children: ReactNode }>;

export interface ProvidersOptions {
  /** Default en-CA (tests never depend on the machine's language). */
  locale?: MobileLocale;
  /** Extra providers, outermost first, inside the app providers. */
  wrappers?: TestWrapper[];
  /** Reuse an i18next instance (e.g. to assert on language changes). */
  i18n?: I18nInstance;
  /** The phone's appearance; default light. */
  colorScheme?: ColorScheme;
  /** The phone's text size (1 = 100 %, 2 = 200 %); default 1. */
  fontScale?: number;
  /** TanStack Query client (Y-01-T22); default a fresh createTestQueryClient() per render. */
  queryClient?: QueryClient;
}

export type RenderWithProvidersOptions = ProvidersOptions & Omit<RenderOptions, "wrapper">;

/** The app providers as a component (for `renderHook` wrappers too). */
export function AppTestProviders({
  children,
  locale = "en-CA",
  wrappers = [],
  i18n,
  colorScheme = "light",
  fontScale = 1,
  queryClient,
}: ProvidersOptions & { children: ReactNode }): ReactElement {
  const [defaultClient] = useState(createTestQueryClient);
  const inner = wrappers.reduceRight<ReactNode>(
    (acc, Wrapper) => <Wrapper>{acc}</Wrapper>,
    children,
  );
  return (
    <I18nProvider locale={locale} instance={i18n}>
      <ThemeProvider colorScheme={colorScheme} fontScale={fontScale}>
        <QueryClientProvider client={queryClient ?? defaultClient}>{inner}</QueryClientProvider>
      </ThemeProvider>
    </I18nProvider>
  );
}

/** A `wrapper` for RNTL's `render` / `renderHook` with the given options. */
export function providersWrapper(options: ProvidersOptions = {}): TestWrapper {
  return function Wrapper({ children }) {
    return <AppTestProviders {...options}>{children}</AppTestProviders>;
  };
}

export async function renderWithProviders(
  ui: ReactElement,
  {
    locale,
    wrappers,
    i18n,
    colorScheme,
    fontScale,
    queryClient,
    ...renderOptions
  }: RenderWithProvidersOptions = {},
) {
  return render(ui, {
    ...renderOptions,
    wrapper: providersWrapper({ locale, wrappers, i18n, colorScheme, fontScale, queryClient }),
  });
}
