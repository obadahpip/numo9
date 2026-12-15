import { Stack } from "expo-router";

import { I18nProvider } from "@/i18n";
import { ThemeProvider } from "@/theme";

export default function RootLayout() {
  return (
    <I18nProvider>
      <ThemeProvider>
        <Stack screenOptions={{ headerShown: false }} />
      </ThemeProvider>
    </I18nProvider>
  );
}
