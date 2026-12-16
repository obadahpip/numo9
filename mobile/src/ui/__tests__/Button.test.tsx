import { fireEvent, screen } from "@testing-library/react-native";

import { flat, touchSize } from "@/test/styles";
import { renderWithProviders } from "@/test/render";
import { colors } from "@/theme";

import { Button, IconButton } from "..";

describe("Button", () => {
  test("primary: role, label, press, touch target ≥ 44", async () => {
    const onPress = jest.fn();
    await renderWithProviders(<Button label="Approve" onPress={onPress} />);
    const button = screen.getByRole("button", { name: "Approve" });
    await fireEvent.press(button);
    expect(onPress).toHaveBeenCalledTimes(1);
    expect(touchSize(button).minHeight).toBeGreaterThanOrEqual(44);
    expect(flat(button.props.style).backgroundColor).toBe(colors.light.surface.accent);
  });

  test.each([
    ["secondary", colors.light.surface.default],
    ["destructive", colors.light.text.danger],
  ] as const)("%s variant colours", async (variant, bg) => {
    await renderWithProviders(<Button label="X" variant={variant} onPress={() => {}} />);
    expect(flat(screen.getByRole("button").props.style).backgroundColor).toBe(bg);
  });

  test("loading: busy, spinner, presses ignored, label announced as in progress", async () => {
    const onPress = jest.fn();
    await renderWithProviders(<Button label="Send" loading onPress={onPress} testID="send" />);
    const button = screen.getByRole("button");
    expect(button.props.accessibilityLabel).toBe("Send, in progress");
    expect(button.props.accessibilityState).toMatchObject({ busy: true });
    expect(screen.getByTestId("send-spinner")).toBeTruthy();
    expect(screen.getByText("Send")).toBeTruthy();
    await fireEvent.press(button);
    expect(onPress).not.toHaveBeenCalled();
  });

  test("disabled with reason: reason shown and given to screen readers as the hint", async () => {
    const onPress = jest.fn();
    await renderWithProviders(
      <Button label="Approve" disabledReason="Needs connection" onPress={onPress} />,
    );
    const button = screen.getByRole("button", { name: "Approve" });
    expect(button.props.accessibilityState).toMatchObject({ disabled: true });
    expect(button.props.accessibilityHint).toBe("Needs connection");
    expect(screen.getByText("Needs connection", { includeHiddenElements: true })).toBeTruthy();
    await fireEvent.press(button);
    expect(onPress).not.toHaveBeenCalled();
  });

  test("fr-CA: long label wraps (never truncated) at 200 %", async () => {
    const label = "Enregistrer et envoyer au client";
    await renderWithProviders(<Button label={label} onPress={() => {}} loading />, {
      locale: "fr-CA",
      fontScale: 2,
    });
    expect(screen.getByRole("button").props.accessibilityLabel).toBe(`${label}, en cours`);
    expect(screen.getByText(label).props.numberOfLines).toBeUndefined();
  });

  test("dark mode uses dark tokens", async () => {
    await renderWithProviders(<Button label="Delete" variant="destructive" onPress={() => {}} />, {
      colorScheme: "dark",
    });
    expect(flat(screen.getByRole("button").props.style).backgroundColor).toBe(
      colors.dark.text.danger,
    );
  });
});

describe("IconButton", () => {
  test("labelled, pressable, ≥ 44 × 44", async () => {
    const onPress = jest.fn();
    await renderWithProviders(
      <IconButton icon="close" accessibilityLabel="Close" onPress={onPress} />,
    );
    const button = screen.getByRole("button", { name: "Close" });
    await fireEvent.press(button);
    expect(onPress).toHaveBeenCalled();
    expect(touchSize(button)).toEqual({ minHeight: 44, minWidth: 44 });
    // The icon itself is hidden from screen readers (the button has the label).
    expect(
      screen.getByTestId("icon-close", { includeHiddenElements: true }).props
        .accessibilityElementsHidden,
    ).toBe(true);
  });

  test("disabled with reason", async () => {
    const onPress = jest.fn();
    await renderWithProviders(
      <IconButton
        icon="refresh"
        accessibilityLabel="Refresh"
        disabledReason="Needs connection"
        onPress={onPress}
      />,
    );
    const button = screen.getByRole("button", { name: "Refresh" });
    expect(button.props.accessibilityHint).toBe("Needs connection");
    await fireEvent.press(button);
    expect(onPress).not.toHaveBeenCalled();
  });
});
