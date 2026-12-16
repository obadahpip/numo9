import { fireEvent, screen, within } from "@testing-library/react-native";
import { useState } from "react";

import { renderWithProviders } from "@/test/render";
import { touchSize } from "@/test/styles";

import {
  AmountKeypadField,
  DateChips,
  DatePicker,
  monthGrid,
  Picker,
  SearchField,
  SegmentedFilter,
  Switch,
  TextField,
} from "..";

const nb = (text: string) => text.replace(/ /g, " ");
const hidden = { includeHiddenElements: true } as const;

describe("TextField", () => {
  test("label, hint, typing (incl. IME composed accents) and submit", async () => {
    const onChange = jest.fn();
    const onSubmit = jest.fn();
    await renderWithProviders(
      <TextField
        label="Supplier"
        hint="As on the receipt"
        onChangeText={onChange}
        onSubmitEditing={onSubmit}
        returnKeyType="next"
        testID="f"
      />,
    );
    const input = screen.getByLabelText("Supplier");
    expect(input.props.accessibilityHint).toBe("As on the receipt");
    expect(input.props.maxFontSizeMultiplier).toBe(2);
    // An IME delivers the composed text (e.g. "é" from a dead key) through onChangeText.
    await fireEvent.changeText(input, "Café Dépôt");
    expect(onChange).toHaveBeenCalledWith("Café Dépôt");
    await fireEvent(input, "submitEditing");
    expect(onSubmit).toHaveBeenCalled();
    expect(touchSize(input).minHeight).toBeGreaterThanOrEqual(44);
  });

  test("error is shown with an icon and announced (fr-CA)", async () => {
    await renderWithProviders(
      <TextField label="Courriel" error="Entrez une adresse valide." optional testID="f" />,
      { locale: "fr-CA" },
    );
    expect(screen.getByLabelText("Courriel").props.accessibilityHint).toBe(
      "Erreur\u00a0: Entrez une adresse valide.",
    );
    expect(screen.getByTestId("f-error")).toHaveTextContent("Entrez une adresse valide.");
    expect(screen.getByText("(Facultatif)")).toBeTruthy();
    expect(screen.getByTestId("icon-error", hidden)).toBeTruthy();
  });

  test("disabled is not editable", async () => {
    await renderWithProviders(<TextField label="Name" disabled />);
    expect(screen.getByLabelText("Name").props.editable).toBe(false);
  });
});

describe("SearchField", () => {
  test("search role, typing, clear button, submit", async () => {
    const onSubmit = jest.fn();
    function Harness() {
      const [q, setQ] = useState("");
      return <SearchField value={q} onChangeText={setQ} onSubmit={onSubmit} testID="s" />;
    }
    await renderWithProviders(<Harness />, { locale: "fr-CA" });
    const input = screen.getByLabelText("Rechercher");
    expect(input.props.accessibilityRole).toBe("search");
    expect(input.props.returnKeyType).toBe("search");
    await fireEvent.changeText(input, "facture");
    await fireEvent(input, "submitEditing");
    expect(onSubmit).toHaveBeenCalledWith("facture");
    const clear = screen.getByRole("button", { name: "Effacer la recherche" });
    expect(touchSize(clear).minHeight).toBeGreaterThanOrEqual(44);
    await fireEvent.press(clear);
    expect(screen.getByLabelText("Rechercher").props.value).toBe("");
    expect(screen.queryByRole("button", { name: "Effacer la recherche" })).toBeNull();
  });
});

describe("AmountKeypadField", () => {
  function Harness({ entry }: { entry?: "keypad" | "keyboard" }) {
    const [cents, setCents] = useState<number | null>(null);
    return (
      <>
        <AmountKeypadField
          label="Montant"
          value={cents}
          onChange={setCents}
          entry={entry}
          invalidMessage="Entrez un montant comme 12,50."
          testID="amt"
        />
        <TextField label="cents" value={String(cents)} testID="out" />
      </>
    );
  }

  test("keypad with automatic decimal; fr-CA separator key shows a comma", async () => {
    await renderWithProviders(<Harness />, { locale: "fr-CA" });
    const field = screen.getByRole("button", { name: "Montant, Saisir le montant" });
    expect(touchSize(field).minHeight).toBeGreaterThanOrEqual(44);
    await fireEvent.press(field);
    for (const key of ["1", "0", "1", "7", "0", "0"]) {
      await fireEvent.press(screen.getByTestId(`amt-key-${key}`));
    }
    expect(screen.getByTestId("amt-display")).toHaveTextContent(nb("1 017,00 $"));
    expect(screen.getByTestId("amt-display").props.accessibilityLabel).toBe(
      "mille dix-sept dollars",
    );
    expect(screen.getByLabelText("cents").props.value).toBe("101700");
    const sep = screen.getByRole("button", { name: "Séparateur décimal" });
    expect(within(sep).getByText(",")).toBeTruthy();
    await fireEvent.press(screen.getByRole("button", { name: "Effacer le dernier chiffre" }));
    expect(screen.getByLabelText("cents").props.value).toBe("10170");
    await fireEvent.press(screen.getByRole("button", { name: "Terminé" }));
    expect(
      screen.getByRole("button", { name: "Montant, cent un dollars et soixante-dix cents" }),
    ).toBeTruthy();
  });

  test("separator key: 1 2 , 5 → 12,50 $", async () => {
    await renderWithProviders(<Harness />, { locale: "fr-CA" });
    await fireEvent.press(screen.getByTestId("amt"));
    for (const key of ["1", "2", "sep", "5"])
      await fireEvent.press(screen.getByTestId(`amt-key-${key}`));
    expect(screen.getByLabelText("cents").props.value).toBe("1250");
  });

  test("keyboard entry accepts the fr-CA decimal comma and rejects unreadable text", async () => {
    await renderWithProviders(<Harness entry="keyboard" />, { locale: "fr-CA" });
    const input = screen.getByLabelText("Montant");
    expect(input.props.keyboardType).toBe("decimal-pad");
    await fireEvent.changeText(input, "12,50");
    expect(screen.getByLabelText("cents").props.value).toBe("1250");
    await fireEvent.changeText(input, "1 017,5");
    expect(screen.getByLabelText("cents").props.value).toBe("101750");
    await fireEvent.changeText(input, "12,345");
    expect(screen.getByText("Entrez un montant comme 12,50.")).toBeTruthy();
    expect(screen.getByLabelText("cents").props.value).toBe("101750"); // no guess
    await fireEvent.changeText(input, "");
    expect(screen.getByLabelText("cents").props.value).toBe("null");
  });
});

describe("DateChips + DatePicker", () => {
  // 2026-11-08 03:30 UTC: still Nov 7 in Toronto.
  const now = new Date("2026-11-08T03:30:00Z");

  function Harness({ max }: { max?: string }) {
    const [date, setDate] = useState<string | null>(null);
    return (
      <>
        <DateChips label="Date" value={date} onChange={setDate} now={now} max={max} testID="d" />
        <TextField label="value" value={String(date)} />
      </>
    );
  }

  test("Today/Yesterday in the organisation's zone; radio semantics", async () => {
    await renderWithProviders(<Harness />);
    const today = screen.getByRole("radio", { name: "Today" });
    expect(touchSize(today).minHeight).toBeGreaterThanOrEqual(44);
    await fireEvent.press(today);
    expect(screen.getByLabelText("value").props.value).toBe("2026-11-07");
    expect(screen.getByRole("radio", { name: "Today" }).props.accessibilityState.checked).toBe(
      true,
    );
    await fireEvent.press(screen.getByRole("radio", { name: "Yesterday" }));
    expect(screen.getByLabelText("value").props.value).toBe("2026-11-06");
  });

  test("Pick a date opens an accessible calendar; picked date shows on the chip (fr-CA)", async () => {
    await renderWithProviders(<Harness max="2026-11-07" />, { locale: "fr-CA" });
    await fireEvent.press(screen.getByRole("radio", { name: "Choisir une date" }));
    expect(screen.getByTestId("d-picker-month")).toHaveTextContent("Novembre 2026");
    // Future days are disabled (max).
    const future = screen.getByTestId("d-picker-day-2026-11-20");
    expect(future.props.accessibilityState.disabled).toBe(true);
    expect(future.props.accessibilityHint).toBe("Non disponible");
    await fireEvent.press(screen.getByRole("button", { name: "Mois précédent" }));
    expect(screen.getByTestId("d-picker-month")).toHaveTextContent("Octobre 2026");
    const day = screen.getByRole("button", { name: "lundi, 26 octobre 2026" });
    expect(touchSize(day).minHeight).toBeGreaterThanOrEqual(44);
    await fireEvent.press(day);
    expect(screen.getByLabelText("value").props.value).toBe("2026-10-26");
    expect(screen.getByRole("radio", { name: "26 oct. 2026, 26 octobre 2026" })).toBeTruthy();
    expect(screen.queryByTestId("d-picker-month")).toBeNull();
  });

  test("monthGrid pads weeks starting on Sunday", () => {
    const weeks = monthGrid("2026-11-01"); // Nov 1 2026 is a Sunday
    expect(weeks[0]?.[0]).toBe("2026-11-01");
    expect(weeks.flat().filter(Boolean)).toHaveLength(30);
    const feb = monthGrid("2026-02-01"); // a Sunday too, 28 days → exactly 4 weeks
    expect(feb).toHaveLength(4);
    expect(monthGrid("2026-10-01")[0]?.slice(0, 4)).toEqual([null, null, null, null]);
  });

  test("DatePicker cancel closes without choosing", async () => {
    const onChange = jest.fn();
    const onClose = jest.fn();
    await renderWithProviders(
      <DatePicker visible value={null} today="2026-11-07" onChange={onChange} onClose={onClose} />,
    );
    await fireEvent.press(screen.getByRole("button", { name: "Cancel" }));
    expect(onClose).toHaveBeenCalled();
    expect(onChange).not.toHaveBeenCalled();
  });
});

describe("Picker", () => {
  const provinces = [
    "Alberta",
    "British Columbia",
    "Manitoba",
    "New Brunswick",
    "Newfoundland and Labrador",
    "Nova Scotia",
    "Ontario",
    "Prince Edward Island",
    "Québec",
    "Saskatchewan",
  ].map((label) => ({ value: label, label }));

  function Harness() {
    const [value, setValue] = useState<string | null>(null);
    return (
      <Picker label="Province" options={provinces} value={value} onChange={setValue} testID="p" />
    );
  }

  test("searchable (> 7 options), accent/typo tolerant, radio semantics, picks and closes", async () => {
    await renderWithProviders(<Harness />);
    await fireEvent.press(screen.getByRole("button", { name: "Province, Choose…" }));
    expect(screen.getAllByRole("radio")).toHaveLength(10);
    await fireEvent.changeText(screen.getByLabelText("Search"), "quebec");
    expect(screen.getAllByRole("radio").map((r) => r.props.accessibilityLabel)).toEqual(["Québec"]);
    await fireEvent.changeText(screen.getByLabelText("Search"), "ontraio");
    expect(screen.getAllByRole("radio").map((r) => r.props.accessibilityLabel)).toEqual([
      "Ontario",
    ]);
    await fireEvent.press(screen.getByRole("radio", { name: "Ontario" }));
    expect(screen.getByRole("button", { name: "Province, Ontario" })).toBeTruthy();
    await fireEvent.press(screen.getByRole("button", { name: "Province, Ontario" }));
    expect(screen.getByRole("radio", { name: "Ontario" }).props.accessibilityState.checked).toBe(
      true,
    );
    expect(screen.getByLabelText("Search").props.value).toBe("");
  });

  test("no results message (fr-CA); short lists have no search", async () => {
    await renderWithProviders(<Harness />, { locale: "fr-CA" });
    await fireEvent.press(screen.getByTestId("p"));
    await fireEvent.changeText(screen.getByLabelText("Rechercher"), "zzz");
    expect(screen.getByText(/Aucun résultat pour « zzz »/)).toBeTruthy();
  });

  test("≤ 7 options: no search field", async () => {
    await renderWithProviders(
      <Picker
        label="Type"
        options={provinces.slice(0, 3)}
        value={null}
        onChange={() => {}}
        testID="t"
      />,
    );
    await fireEvent.press(screen.getByTestId("t"));
    expect(screen.queryByLabelText("Search")).toBeNull();
    expect(screen.getAllByRole("radio")).toHaveLength(3);
  });
});

describe("Switch", () => {
  test("whole row toggles; switch role with checked state; ≥ 44", async () => {
    function Harness() {
      const [on, setOn] = useState(false);
      return (
        <Switch label="Use Face ID" value={on} onValueChange={setOn} description="Unlock faster" />
      );
    }
    await renderWithProviders(<Harness />);
    const row = screen.getByRole("switch", { name: "Use Face ID" });
    expect(row.props.accessibilityState.checked).toBe(false);
    expect(touchSize(row).minHeight).toBeGreaterThanOrEqual(44);
    await fireEvent.press(row);
    expect(
      screen.getByRole("switch", { name: "Use Face ID" }).props.accessibilityState.checked,
    ).toBe(true);
  });

  test("disabled with reason", async () => {
    const onChange = jest.fn();
    await renderWithProviders(
      <Switch
        label="Notifications"
        value={false}
        onValueChange={onChange}
        disabledReason="Turn on notifications in Settings"
      />,
    );
    const row = screen.getByRole("switch", { name: "Notifications" });
    expect(row.props.accessibilityHint).toBe("Turn on notifications in Settings");
    await fireEvent.press(row);
    expect(onChange).not.toHaveBeenCalled();
  });
});

describe("SegmentedFilter", () => {
  test("tabs with selected state, counts in the label, ≥ 44", async () => {
    function Harness() {
      const [value, setValue] = useState<"all" | "draft" | "overdue">("all");
      return (
        <SegmentedFilter
          accessibilityLabel="Statut"
          value={value}
          onChange={setValue}
          options={[
            { value: "all", label: "Toutes" },
            { value: "draft", label: "Brouillons" },
            { value: "overdue", label: "En retard", count: 3 },
          ]}
        />
      );
    }
    await renderWithProviders(<Harness />, { locale: "fr-CA", fontScale: 2 });
    const tabs = screen.getAllByRole("tab");
    expect(tabs).toHaveLength(3);
    expect(tabs.every((tab) => touchSize(tab).minHeight >= 44)).toBe(true);
    const overdue = screen.getByRole("tab", { name: "En retard, 3" });
    await fireEvent.press(overdue);
    expect(
      screen.getByRole("tab", { name: "En retard, 3" }).props.accessibilityState.selected,
    ).toBe(true);
    expect(screen.getByRole("tab", { name: "Toutes" }).props.accessibilityState.selected).toBe(
      false,
    );
  });
});
