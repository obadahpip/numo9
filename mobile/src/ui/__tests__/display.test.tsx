import { fireEvent, screen } from "@testing-library/react-native";

import { flat, touchSize } from "@/test/styles";
import { renderWithProviders } from "@/test/render";
import { colors } from "@/theme";

import { AmountText, Card, Icon, ICONS, ListRow, StatusChip, Text } from "..";

const nb = (text: string) => text.replace(/ /g, " ");

describe("Card", () => {
  test("static card is not a button; pressable card has role + label + ≥ 44", async () => {
    const onPress = jest.fn();
    await renderWithProviders(
      <>
        <Card testID="static">
          <Text>Cash</Text>
        </Card>
        <Card onPress={onPress} accessibilityLabel="Open bank account">
          <Text>Chequing</Text>
        </Card>
      </>,
    );
    expect(screen.getByTestId("static").props.accessibilityRole).toBeUndefined();
    const card = screen.getByRole("button", { name: "Open bank account" });
    await fireEvent.press(card);
    expect(onPress).toHaveBeenCalled();
    expect(touchSize(card).minHeight).toBeGreaterThanOrEqual(44);
  });
});

describe("ListRow", () => {
  test("one accessible element with a composed label; chevron when pressable", async () => {
    const onPress = jest.fn();
    await renderWithProviders(
      <ListRow
        title="Invoice 101-1"
        subtitle="Maple Leaf Inc."
        value="$1,017.00"
        detail="Overdue"
        onPress={onPress}
      />,
    );
    const row = screen.getByRole("button", {
      name: "Invoice 101-1, Maple Leaf Inc., $1,017.00, Overdue",
    });
    await fireEvent.press(row);
    expect(onPress).toHaveBeenCalled();
    expect(touchSize(row).minHeight).toBeGreaterThanOrEqual(44);
    expect(screen.getByTestId("icon-chevronRight", { includeHiddenElements: true })).toBeTruthy();
  });

  test.each([
    [1, "row"],
    [1.5, "column"],
    [2, "column"],
  ])("reflows at %s× text: body is %s", async (fontScale, direction) => {
    await renderWithProviders(
      <ListRow testID="r" title="Facture 101" value="1 017,00 $" detail="En retard" />,
      { fontScale, locale: "fr-CA" },
    );
    expect(flat(screen.getByTestId("r-body").props.style).flexDirection).toBe(direction);
    expect(screen.queryByTestId("icon-chevronRight", { includeHiddenElements: true })).toBeNull();
  });

  test("node values add their spoken text via accessibilityValueText", async () => {
    await renderWithProviders(
      <ListRow
        testID="row"
        title="Bill 88"
        value={<AmountText value="12.00" />}
        accessibilityValueText="twelve dollars"
      />,
    );
    expect(screen.getByTestId("row").props.accessibilityLabel).toBe("Bill 88, twelve dollars");
  });
});

describe("StatusChip", () => {
  test.each([
    ["success", "success"],
    ["warning", "warning"],
    ["danger", "error"],
    ["info", "info"],
    ["neutral", "circle"],
  ] as const)("%s: text + icon, never colour alone", async (tone, icon) => {
    await renderWithProviders(<StatusChip label="Paid" tone={tone} testID="chip" />);
    const chip = screen.getByTestId("chip");
    expect(chip.props.accessibilityLabel).toBe("Paid");
    expect(screen.getByText("Paid")).toBeTruthy();
    expect(screen.getByTestId(`icon-${icon}`, { includeHiddenElements: true })).toBeTruthy();
  });

  test("fr-CA label and dark colours", async () => {
    await renderWithProviders(<StatusChip label="En retard" tone="danger" testID="chip" />, {
      locale: "fr-CA",
      colorScheme: "dark",
    });
    expect(flat(screen.getByTestId("chip").props.style).backgroundColor).toBe(
      colors.dark.surface.dangerSubtle,
    );
    expect(flat(screen.getByText("En retard").props.style).color).toBe(colors.dark.text.danger);
  });
});

describe("AmountText", () => {
  test("en-CA: web format and spoken label", async () => {
    await renderWithProviders(<AmountText value="1017.00" />);
    const text = screen.getByText("$1,017.00");
    expect(text.props.accessibilityLabel).toBe("one thousand seventeen dollars");
    expect(flat(text.props.style).fontVariant).toEqual(["tabular-nums"]);
  });

  test("fr-CA, negatives, zero, cents and sign", async () => {
    await renderWithProviders(
      <>
        <AmountText value="1017.00" testID="a" />
        <AmountText value={{ cents: -1250 }} testID="b" toneBySign />
        <AmountText value="0" testID="c" />
        <AmountText value="5" sign="always" testID="d" />
      </>,
      { locale: "fr-CA" },
    );
    expect(screen.getByTestId("a")).toHaveTextContent(nb("1 017,00 $"));
    expect(screen.getByTestId("a").props.accessibilityLabel).toBe("mille dix-sept dollars");
    expect(screen.getByTestId("b")).toHaveTextContent(nb("-12,50 $"));
    expect(screen.getByTestId("b").props.accessibilityLabel).toBe(
      "moins douze dollars et cinquante cents",
    );
    expect(flat(screen.getByTestId("b").props.style).color).toBe(colors.light.text.danger);
    expect(screen.getByTestId("c")).toHaveTextContent(nb("0,00 $"));
    expect(screen.getByTestId("c").props.accessibilityLabel).toBe("zéro dollar");
    expect(screen.getByTestId("d")).toHaveTextContent(nb("+5,00 $"));
    expect(screen.getByTestId("d").props.accessibilityLabel).toBe("plus cinq dollars");
  });

  test("foreign currency shows its code", async () => {
    await renderWithProviders(<AmountText value="20" currency="USD" testID="u" />);
    expect(screen.getByTestId("u")).toHaveTextContent(nb("USD 20.00"));
    expect(screen.getByTestId("u").props.accessibilityLabel).toBe("twenty US dollars");
  });

  test("masked hides the figure from sight and from screen readers", async () => {
    await renderWithProviders(<AmountText value="1017.00" masked testID="m" />, {
      locale: "fr-CA",
    });
    expect(screen.queryByText(/1.017/)).toBeNull();
    expect(screen.getByTestId("m").props.accessibilityLabel).toBe("Montant masqué");
  });
});

describe("Icon set", () => {
  test("every icon renders; labelled icons are images for screen readers", async () => {
    await renderWithProviders(
      <>
        {Object.keys(ICONS).map((name) => (
          <Icon key={name} name={name as keyof typeof ICONS} />
        ))}
        <Icon name="lock" accessibilityLabel="Locked period" />
      </>,
      { fontScale: 2 },
    );
    expect(screen.getAllByTestId(/^icon-/, { includeHiddenElements: true }).length).toBe(
      Object.keys(ICONS).length + 1,
    );
    expect(screen.getByLabelText("Locked period").props.accessibilityRole).toBe("image");
    expect(screen.getByTestId("icon-check", { includeHiddenElements: true }).props.width).toBe(40); // 20 pt × 200 %
  });
});
