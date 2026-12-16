import { Stack } from "expo-router";

import { I18nProvider } from "@/i18n";
import { QueryProvider } from "@/query";
import { ThemeProvider } from "@/theme";

export default function RootLayout() {
  return (
    <I18nProvider>
      <ThemeProvider>
        <QueryProvider>
          <Stack screenOptions={{ headerShown: false }} />
        </QueryProvider>
      </ThemeProvider>
    </I18nProvider>
  );
}
