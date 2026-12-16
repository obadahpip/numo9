/**
 * Y-01-T29: Privacy mode masks AmountText everywhere (read "Amount hidden"), long press reveals
 * one amount; app-switcher cover on background/inactive; screen-capture block on sensitive screens.
 */
import { act, fireEvent, screen } from "@testing-library/react-native";
import * as ScreenCapture from "expo-screen-capture";
import { useState } from "react";
import { AppState, Text, type AppStateStatus } from "react-native";

import { renderWithProviders } from "@/test/render";
import { AmountText, Button } from "@/ui";
import { REVEAL_MS } from "@/ui/AmountText";

import {
  PrivacyModeProvider,
  PrivacyModeSwitch,
  PrivacyShield,
  usePrivacyMode,
  useScreenCaptureBlock,
} from "..";

jest.mock("expo-screen-capture", () => ({
  preventScreenCaptureAsync: jest.fn(async () => undefined),
  allowScreenCaptureAsync: jest.fn(async () => undefined),
  enableAppSwitcherProtectionAsync: jest.fn(async () => undefined),
  disableAppSwitcherProtectionAsync: jest.fn(async () => undefined),
}));

afterEach(() => {
  jest.clearAllMocks();
  jest.restoreAllMocks();
  jest.useRealTimers();
});

function Toggle() {
  const { togglePrivacyMode } = usePrivacyMode();
  return <Button label="toggle" onPress={togglePrivacyMode} />;
}

describe("Privacy mode", () => {
  test("masks every AmountText with no screen changes; screen readers hear 'Amount hidden'", async () => {
    await renderWithProviders(
      <PrivacyModeProvider>
        <Toggle />
        <AmountText value="1017.00" testID="a" />
        <AmountText value="-994.17" testID="b" />
        <AmountText value="5.00" masked={false} testID="keypad" />
      </PrivacyModeProvider>,
    );
    expect(screen.getByTestId("a")).toHaveTextContent("$1,017.00");
    await fireEvent.press(screen.getByRole("button", { name: "toggle" }));
    expect(screen.queryByText("$1,017.00")).toBeNull();
    expect(screen.queryByText("-$994.17")).toBeNull();
    expect(screen.getAllByText("••••••")).toHaveLength(2);
    expect(screen.getAllByLabelText("Amount hidden").length).toBeGreaterThanOrEqual(2);
    expect(screen.getByTestId("keypad")).toHaveTextContent("$5.00");
  });

  test("long press reveals one amount, which hides again after REVEAL_MS", async () => {
    jest.useFakeTimers();
    await renderWithProviders(
      <PrivacyModeProvider initial>
        <AmountText value="1017.00" />
        <AmountText value="25.00" />
      </PrivacyModeProvider>,
    );
    const hidden = screen.getAllByRole("text", { name: "Amount hidden" });
    expect(hidden[0]?.props.accessibilityHint).toBe(
      "Touch and hold to show the amount for a few seconds",
    );
    await fireEvent(hidden[0]!, "longPress");
    expect(screen.getByText("$1,017.00")).toBeTruthy();
    expect(screen.queryByText("$25.00")).toBeNull();
    await act(async () => jest.advanceTimersByTime(REVEAL_MS));
    expect(screen.queryByText("$1,017.00")).toBeNull();
  });

  test("screen-reader action 'Show amount' reveals (fr-CA labels)", async () => {
    await renderWithProviders(
      <PrivacyModeProvider initial>
        <AmountText value="1017.00" />
      </PrivacyModeProvider>,
      { locale: "fr-CA" },
    );
    const el = screen.getByRole("text", { name: "Montant masqué" });
    expect(el.props.accessibilityActions).toEqual([
      { name: "longpress", label: "Afficher le montant" },
    ]);
    await fireEvent(el, "accessibilityAction", { nativeEvent: { actionName: "longpress" } });
    expect(screen.getByText("1 017,00 $".replace(/ /g, " "))).toBeTruthy();
  });

  test("masked={true} is never revealable; outside a provider amounts show", async () => {
    await renderWithProviders(
      <>
        <AmountText value="1.00" masked testID="m" />
        <AmountText value="2.00" testID="n" />
      </>,
    );
    expect(screen.getByTestId("m")).toHaveTextContent("••••••");
    expect(screen.getByLabelText("Amount hidden")).toBe(screen.getByTestId("m"));
    expect(screen.queryByHintText(/Touch and hold/)).toBeNull();
    expect(screen.getByTestId("n")).toHaveTextContent("$2.00");
  });

  test("the switch persists the choice for the next start", async () => {
    const map = new Map<string, string>();
    const storage = {
      getString: (k: string) => map.get(k),
      set: (k: string, v: string) => void map.set(k, v),
    };
    await renderWithProviders(
      <PrivacyModeProvider storage={storage}>
        <PrivacyModeSwitch />
        <AmountText value="3.00" />
      </PrivacyModeProvider>,
    );
    await fireEvent(screen.getByRole("switch", { name: /Privacy mode/ }), "valueChange", true);
    expect(map.get("privacy-mode")).toBe("1");
    expect(screen.queryByText("$3.00")).toBeNull();

    await renderWithProviders(
      <PrivacyModeProvider storage={storage}>
        <AmountText value="4.00" />
      </PrivacyModeProvider>,
    );
    expect(screen.queryByText("$4.00")).toBeNull();
  });
});

function captureAppState(initial: AppStateStatus = "active") {
  const listeners: ((state: AppStateStatus) => void)[] = [];
  Object.defineProperty(AppState, "currentState", { value: initial, configurable: true });
  jest.spyOn(AppState, "addEventListener").mockImplementation((_type, listener) => {
    listeners.push(listener as (state: AppStateStatus) => void);
    return { remove: () => undefined } as ReturnType<typeof AppState.addEventListener>;
  });
  return (state: AppStateStatus) => listeners.forEach((listener) => listener(state));
}

describe("PrivacyShield (app switcher)", () => {
  test.each(["ios", "android"])("%s: covered while inactive/background", async (platform) => {
    const emit = captureAppState();
    await renderWithProviders(
      <PrivacyShield platform={platform}>
        <Text>Balance</Text>
      </PrivacyShield>,
    );
    expect(screen.queryByTestId("privacy-shield", { includeHiddenElements: true })).toBeNull();
    await act(async () => emit("inactive"));
    const shield = screen.getByTestId("privacy-shield", { includeHiddenElements: true });
    expect(shield.props.importantForAccessibility).toBe("no-hide-descendants");
    await act(async () => emit("background"));
    expect(screen.getByTestId("privacy-shield", { includeHiddenElements: true })).toBeTruthy();
    await act(async () => emit("active"));
    expect(screen.queryByTestId("privacy-shield", { includeHiddenElements: true })).toBeNull();
    expect(ScreenCapture.enableAppSwitcherProtectionAsync).toHaveBeenCalledTimes(
      platform === "ios" ? 1 : 0,
    );
  });
});

describe("useScreenCaptureBlock", () => {
  function Sensitive() {
    useScreenCaptureBlock();
    return <Text>SIN on file</Text>;
  }
  function Host() {
    const [open, setOpen] = useState(true);
    return (
      <>
        {open ? <Sensitive /> : null}
        <Button label="close" onPress={() => setOpen(false)} />
      </>
    );
  }

  test("blocks capture while the sensitive screen is mounted, with its own key", async () => {
    await renderWithProviders(<Host />);
    expect(ScreenCapture.preventScreenCaptureAsync).toHaveBeenCalledTimes(1);
    const key = jest.mocked(ScreenCapture.preventScreenCaptureAsync).mock.calls[0]?.[0];
    expect(key).toMatch(/^numo9-sensitive-/);
    await fireEvent.press(screen.getByRole("button", { name: "close" }));
    expect(ScreenCapture.allowScreenCaptureAsync).toHaveBeenCalledWith(key);
  });
});
