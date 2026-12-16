import { act, fireEvent, render, screen } from "@testing-library/react-native";
import * as Localization from "expo-localization";
import { Pressable, Text } from "react-native";

import { renderWithProviders } from "@/test/render";

import { createI18n, I18nProvider, initialLocale, setMissingKeyReporter, useI18n, useT } from "..";

function mockDevice(...tags: string[]) {
  jest
    .spyOn(Localization, "getLocales")
    .mockReturnValue(
      tags.map((tag) => ({ languageTag: tag, languageCode: tag.split("-")[0] ?? null })) as never,
    );
}

afterEach(() => {
  jest.restoreAllMocks();
  setMissingKeyReporter(null);
});

function Probe() {
  const t = useT();
  const { locale, setLanguage } = useI18n();
  return (
    <>
      <Text testID="label">{t("mobileUi.language.label")}</Text>
      <Text testID="locale">{locale}</Text>
      <Text testID="plural">{t("auth.common.rateLimited", { minutes: 2 })}</Text>
      <Pressable
        accessibilityRole="button"
        accessibilityLabel="switch"
        onPress={() => void setLanguage(locale === "fr-CA" ? "en-CA" : "fr-CA")}
      />
    </>
  );
}

test("ICU messages (plural) render in both locales", () => {
  const en = createI18n("en-CA");
  const fr = createI18n("fr-CA");
  expect(en.t("mobileUi.language.label")).toBe("Language");
  expect(fr.t("mobileUi.language.label")).toBe("Langue");
  expect(en.t("auth.common.rateLimited", { minutes: 1 })).toContain("1 minute ");
  expect(en.t("auth.common.rateLimited", { minutes: 5 })).toContain("5 minutes");
  expect(fr.t("auth.common.rateLimited", { minutes: 5 })).toMatch(/5 minutes/);
});

test("language = profile, then device, then en-CA", () => {
  mockDevice("de-DE", "fr-CA");
  expect(initialLocale()).toBe("fr-CA");
  expect(initialLocale("en-ca")).toBe("en-CA");
  mockDevice("es-MX");
  expect(initialLocale()).toBe("en-CA");
  expect(initialLocale(null)).toBe("en-CA");
});

test("provider without overrides follows the device; profile wins over the device", async () => {
  mockDevice("fr-CA");
  await render(
    <I18nProvider>
      <Probe />
    </I18nProvider>,
  );
  expect(screen.getByTestId("label")).toHaveTextContent("Langue");
  await render(
    <I18nProvider profileLocale="en-ca">
      <Probe />
    </I18nProvider>,
  );
  expect(screen.getByTestId("label")).toHaveTextContent("Language");
});

test("setLanguage() re-renders the app in the new language and reports the change", async () => {
  await renderWithProviders(<Probe />);
  expect(screen.getByTestId("label")).toHaveTextContent("Language");
  await fireEvent.press(screen.getByLabelText("switch"));
  expect(screen.getByTestId("label")).toHaveTextContent("Langue");
  expect(screen.getByTestId("locale")).toHaveTextContent("fr-CA");
  expect(screen.getByTestId("plural")).toHaveTextContent(/2 minutes/);
});

test("onLanguageChange is called after a switch (PATCH /api/v1/me)", async () => {
  const onChange = jest.fn();
  await render(
    <I18nProvider locale="en-CA" onLanguageChange={onChange}>
      <Probe />
    </I18nProvider>,
  );
  await fireEvent.press(screen.getByLabelText("switch"));
  expect(onChange).toHaveBeenCalledWith("fr-CA");
});

test("a key missing in every catalogue is reported once; fr falls back to English text", () => {
  const report = jest.fn();
  setMissingKeyReporter(report);
  const fr = createI18n("fr-CA");
  fr.t("mobileUi.doesNotExist");
  fr.t("mobileUi.doesNotExist");
  expect(report).toHaveBeenCalledTimes(1);
  expect(report).toHaveBeenCalledWith("mobileUi.doesNotExist", "fr-CA");
  fr.addResource("en-CA", "translation", "mobileUi.onlyEnglish", "Only English");
  expect(fr.t("mobileUi.onlyEnglish")).toBe("Only English");
});

test("changing language with act keeps react-i18next in sync", async () => {
  const i18n = createI18n("en-CA");
  await renderWithProviders(<Probe />, { i18n });
  await act(async () => {
    await i18n.changeLanguage("fr-CA");
  });
  expect(screen.getByTestId("label")).toHaveTextContent("Langue");
  expect(screen.getByTestId("locale")).toHaveTextContent("fr-CA");
});
