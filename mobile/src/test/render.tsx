/**
 * Test helper (Y-01-T10…T08): render inside the app's providers.
 *
 *   await renderWithProviders(<Screen />, { locale: "fr-CA" });
 *
 * Composable: pass `wrappers` (outermost first) for extra providers a test needs, or extend
 * `AppTestProviders` here when a new app-wide provider (query client, auth…) is added.
 */
import { render, type RenderOptions } from "@testing-library/react-native";
import type { ComponentType, ReactElement, ReactNode } from "react";

import { I18nProvider, type I18nInstance, type MobileLocale } from "@/i18n";

export type TestWrapper = ComponentType<{ children: ReactNode }>;

export interface ProvidersOptions {
  /** Default en-CA (tests never depend on the machine's language). */
  locale?: MobileLocale;
  /** Extra providers, outermost first, inside the app providers. */
  wrappers?: TestWrapper[];
  /** Reuse an i18next instance (e.g. to assert on language changes). */
  i18n?: I18nInstance;
}

export type RenderWithProvidersOptions = ProvidersOptions & Omit<RenderOptions, "wrapper">;

/** The app providers as a component (for `renderHook` wrappers too). */
export function AppTestProviders({
  children,
  locale = "en-CA",
  wrappers = [],
  i18n,
}: ProvidersOptions & { children: ReactNode }): ReactElement {
  const inner = wrappers.reduceRight<ReactNode>(
    (acc, Wrapper) => <Wrapper>{acc}</Wrapper>,
    children,
  );
  return (
    <I18nProvider locale={locale} instance={i18n}>
      {inner}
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
  { locale, wrappers, i18n, ...renderOptions }: RenderWithProvidersOptions = {},
) {
  return render(ui, {
    ...renderOptions,
    wrapper: providersWrapper({ locale, wrappers, i18n }),
  });
}
