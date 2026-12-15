import { act, fireEvent, screen } from "@testing-library/react-native";
import { Pressable, Text as RNText } from "react-native";

import { renderWithProviders } from "@/test/render";
import { touchSize } from "@/test/styles";

import {
  ConfirmSheet,
  EmptyState,
  ErrorState,
  GatedCard,
  OfflineBanner,
  OfflineScreen,
  Sheet,
  shortReference,
  SkeletonList,
  SkeletonText,
  SnackbarProvider,
  useSnackbar,
} from "..";

const nb = (text: string) => text.replace(/ /g, " ");
const hidden = { includeHiddenElements: true } as const;

describe("Skeleton", () => {
  test("one busy 'Loading…' region; the blocks are hidden from screen readers", async () => {
    await renderWithProviders(
      <>
        <SkeletonText lines={3} testID="text" />
        <SkeletonList rows={2} testID="list" />
      </>,
      { locale: "fr-CA" },
    );
    const regions = screen.getAllByRole("progressbar", { name: "Chargement…" });
    expect(regions).toHaveLength(2);
    expect(regions[0]?.props.accessibilityState).toMatchObject({ busy: true });
  });
});

describe("EmptyState", () => {
  test("title, body and action", async () => {
    const onPress = jest.fn();
    await renderWithProviders(
      <EmptyState
        title="No invoices yet"
        body="Invoices you create appear here."
        action={{ label: "Create invoice", onPress }}
      />,
    );
    expect(screen.getByRole("header", { name: "No invoices yet" })).toBeTruthy();
    await fireEvent.press(screen.getByRole("button", { name: "Create invoice" }));
    expect(onPress).toHaveBeenCalled();
  });
});

describe("ErrorState", () => {
  test("default cause/fix text, ref code, retry (en + fr)", async () => {
    const onRetry = jest.fn();
    await renderWithProviders(<ErrorState reference="7F3A" onRetry={onRetry} testID="e" />);
    expect(screen.getByText("This didn't load")).toBeTruthy();
    expect(screen.getByTestId("e-ref")).toHaveTextContent("Ref: 7F3A");
    const alert = screen.getByRole("alert");
    expect(alert.props.accessibilityLabel).toContain("Reference code 7F3A");
    await fireEvent.press(screen.getByRole("button", { name: "Try again" }));
    expect(onRetry).toHaveBeenCalled();
  });

  test("fr-CA, retrying is busy", async () => {
    await renderWithProviders(
      <ErrorState reference="00AB" onRetry={() => {}} retrying compact testID="e" />,
      {
        locale: "fr-CA",
      },
    );
    expect(screen.getByTestId("e-ref")).toHaveTextContent("Réf. : 00AB");
    expect(screen.getByRole("button").props.accessibilityState).toMatchObject({ busy: true });
  });

  test("shortReference is stable per request id and 4 hex chars", () => {
    expect(shortReference("req_123")).toBe(shortReference("req_123"));
    expect(shortReference("req_123")).toMatch(/^[0-9A-F]{4}$/);
    expect(shortReference("req_124")).not.toBe(shortReference("req_123"));
    expect(shortReference()).toMatch(/^[0-9A-F]{4}$/);
  });
});

describe("Offline", () => {
  test("banner: queue count (plural), updated time, retry", async () => {
    const onRetry = jest.fn();
    await renderWithProviders(
      <OfflineBanner queueCount={2} updatedAt="10:42 a.m." onRetry={onRetry} />,
    );
    expect(screen.getByText("You're offline. 2 items waiting to send.")).toBeTruthy();
    expect(screen.getByText("Updated 10:42 a.m.")).toBeTruthy();
    await fireEvent.press(screen.getByRole("button", { name: "Try again" }));
    expect(onRetry).toHaveBeenCalled();
  });

  test("banner fr-CA: singular and zero", async () => {
    const { rerender } = await renderWithProviders(<OfflineBanner queueCount={1} />, {
      locale: "fr-CA",
    });
    expect(screen.getByText("Vous êtes hors ligne. 1 élément en attente d’envoi.")).toBeTruthy();
    await rerender(<OfflineBanner queueCount={0} />);
    expect(screen.getByText("Vous êtes hors ligne. Données enregistrées affichées.")).toBeTruthy();
  });

  test("full screen (ADR-006): title, items waiting, retry with progress", async () => {
    const onRetry = jest.fn();
    const { rerender } = await renderWithProviders(
      <OfflineScreen queueCount={3} onRetry={onRetry} testID="off" />,
    );
    expect(screen.getByRole("header", { name: "You're offline" })).toBeTruthy();
    expect(screen.getByTestId("off-queue")).toHaveTextContent(/^3 items are waiting to send\./);
    const retry = screen.getByRole("button", { name: "Try again" });
    expect(touchSize(retry).minHeight).toBeGreaterThanOrEqual(44);
    await fireEvent.press(retry);
    expect(onRetry).toHaveBeenCalledTimes(1);
    await rerender(<OfflineScreen queueCount={3} onRetry={onRetry} retrying testID="off" />);
    const busy = screen.getByRole("button");
    expect(busy.props.accessibilityLabel).toBe("Checking the connection…, in progress");
    await fireEvent.press(busy);
    expect(onRetry).toHaveBeenCalledTimes(1);
  });

  test("full screen fr-CA, nothing waiting", async () => {
    await renderWithProviders(<OfflineScreen queueCount={0} onRetry={() => {}} testID="off" />, {
      locale: "fr-CA",
    });
    expect(screen.getByText("Vous êtes hors ligne")).toBeTruthy();
    expect(screen.getByTestId("off-queue")).toHaveTextContent("Rien n’est en attente d’envoi.");
    expect(screen.getByRole("button", { name: "Réessayer" })).toBeTruthy();
  });
});

describe("Snackbar with Undo", () => {
  beforeEach(() => jest.useFakeTimers());
  afterEach(() => jest.useRealTimers());

  function Trigger({ onUndo, onTimeout }: { onUndo: () => void; onTimeout: () => void }) {
    const { show } = useSnackbar();
    return (
      <Pressable
        accessibilityRole="button"
        accessibilityLabel="archive"
        onPress={() => show({ message: "Draft archived", onUndo, onTimeout })}
      >
        <RNText>archive</RNText>
      </Pressable>
    );
  }

  test("Undo within 5 s calls onUndo, not onTimeout", async () => {
    const onUndo = jest.fn();
    const onTimeout = jest.fn();
    await renderWithProviders(<Trigger onUndo={onUndo} onTimeout={onTimeout} />, {
      wrappers: [SnackbarProvider],
    });
    await fireEvent.press(screen.getByRole("button", { name: "archive" }));
    expect(screen.getByText("Draft archived")).toBeTruthy();
    await act(async () => {
      jest.advanceTimersByTime(4000);
    });
    await fireEvent.press(screen.getByRole("button", { name: "Undo" }));
    expect(onUndo).toHaveBeenCalledTimes(1);
    expect(screen.queryByText("Draft archived")).toBeNull();
    await act(async () => {
      jest.advanceTimersByTime(5000);
    });
    expect(onTimeout).not.toHaveBeenCalled();
  });

  test("after 5 s it disappears and commits (onTimeout); fr-CA labels", async () => {
    const onUndo = jest.fn();
    const onTimeout = jest.fn();
    await renderWithProviders(<Trigger onUndo={onUndo} onTimeout={onTimeout} />, {
      wrappers: [SnackbarProvider],
      locale: "fr-CA",
    });
    await fireEvent.press(screen.getByRole("button", { name: "archive" }));
    expect(screen.getByRole("button", { name: "Annuler" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Fermer" })).toBeTruthy();
    await act(async () => {
      jest.advanceTimersByTime(4999);
    });
    expect(onTimeout).not.toHaveBeenCalled();
    await act(async () => {
      jest.advanceTimersByTime(1);
    });
    expect(onTimeout).toHaveBeenCalledTimes(1);
    expect(onUndo).not.toHaveBeenCalled();
    expect(screen.queryByTestId("snackbar")).toBeNull();
  });

  test("a second message commits the first", async () => {
    const onTimeout = jest.fn();
    await renderWithProviders(<Trigger onUndo={() => {}} onTimeout={onTimeout} />, {
      wrappers: [SnackbarProvider],
    });
    await fireEvent.press(screen.getByRole("button", { name: "archive" }));
    await fireEvent.press(screen.getByRole("button", { name: "archive" }));
    expect(onTimeout).toHaveBeenCalledTimes(1);
    expect(screen.getAllByText("Draft archived")).toHaveLength(1);
  });
});

describe("ConfirmSheet", () => {
  const rows = [
    { label: "Supplier", value: "Bureau en Gros" },
    { label: "Account", value: "6100 · Office supplies" },
    { label: "GST/HST", amount: "143.81" },
    { label: "Total", amount: "1250.00", strong: true },
  ];

  test("summary rows with spoken amounts, named confirm action, cancel", async () => {
    const onConfirm = jest.fn();
    const onCancel = jest.fn();
    await renderWithProviders(
      <ConfirmSheet
        visible
        title="Approve bill?"
        rows={rows}
        message="Everyone in the organisation sees it as approved."
        confirmLabel="Approve $1,250.00"
        onConfirm={onConfirm}
        onCancel={onCancel}
        testID="c"
      />,
    );
    expect(screen.getByRole("header", { name: "Approve bill?" })).toBeTruthy();
    expect(screen.getByText("Bureau en Gros")).toBeTruthy();
    expect(screen.getByLabelText("one thousand two hundred fifty dollars")).toHaveTextContent(
      "$1,250.00",
    );
    expect(
      screen.getByLabelText("one hundred forty-three dollars and eighty-one cents"),
    ).toBeTruthy();
    expect(screen.getByText("Everyone in the organisation sees it as approved.")).toBeTruthy();
    await fireEvent.press(screen.getByRole("button", { name: "Approve $1,250.00" }));
    expect(onConfirm).toHaveBeenCalled();
    await fireEvent.press(screen.getByRole("button", { name: "Cancel" }));
    expect(onCancel).toHaveBeenCalledTimes(1);
    // No ✕ button: Cancel is the explicit way out; the backdrop (outside the modal region that
    // screen readers stay in) also cancels.
    expect(screen.queryByTestId("icon-close", hidden)).toBeNull();
    await fireEvent.press(screen.getByTestId("c-backdrop", hidden));
    expect(onCancel).toHaveBeenCalledTimes(2);
  });

  test("offline: confirm disabled with the reason; fr-CA amounts", async () => {
    const onConfirm = jest.fn();
    await renderWithProviders(
      <ConfirmSheet
        visible
        title="Approuver la facture?"
        rows={rows}
        confirmLabel="Approuver"
        confirmDisabledReason="L’approbation nécessite une connexion."
        onConfirm={onConfirm}
        onCancel={() => {}}
      />,
      { locale: "fr-CA" },
    );
    const confirm = screen.getByRole("button", { name: "Approuver" });
    expect(confirm.props.accessibilityHint).toBe("L’approbation nécessite une connexion.");
    await fireEvent.press(confirm);
    expect(onConfirm).not.toHaveBeenCalled();
    expect(screen.getByText(nb("1 250,00 $"))).toBeTruthy();
    expect(screen.getByRole("button", { name: "Annuler" })).toBeTruthy();
  });

  test("loading: confirm busy, cancel disabled", async () => {
    await renderWithProviders(
      <ConfirmSheet
        visible
        title="Send?"
        rows={rows}
        confirmLabel="Send"
        loading
        onConfirm={() => {}}
        onCancel={() => {}}
      />,
    );
    expect(
      screen.getByRole("button", { name: "Send, in progress" }).props.accessibilityState,
    ).toMatchObject({ busy: true });
    expect(screen.getByRole("button", { name: "Cancel" }).props.accessibilityState).toMatchObject({
      disabled: true,
    });
  });
});

describe("GatedCard", () => {
  test("names the product, text from i18n, opens the packages page on the web", async () => {
    const open = jest.fn();
    await renderWithProviders(
      <GatedCard
        product="Payroll"
        feature="Pay runs"
        webUrl="https://app.numo9.ca/settings/packages"
        onOpenWeb={open}
      />,
    );
    expect(screen.getByText("Included in Payroll")).toBeTruthy();
    expect(
      screen.getByText(
        "Pay runs is part of the Payroll product. Your package doesn't include it yet.",
      ),
    ).toBeTruthy();
    expect(screen.getByText("Ask your organisation's owner to add it.")).toBeTruthy();
    const link = screen.getByRole("button", { name: "See packages on the web" });
    expect(link.props.accessibilityHint).toBe("Opens in your browser");
    await fireEvent.press(link);
    expect(open).toHaveBeenCalledWith("https://app.numo9.ca/settings/packages");
  });

  test("fr-CA; owners are not told to ask the owner; default opens with Linking", async () => {
    const { Linking } = jest.requireActual<typeof import("react-native")>("react-native");
    const spy = jest.spyOn(Linking, "openURL").mockResolvedValue(undefined);
    await renderWithProviders(
      <GatedCard
        product="Finances"
        feature="Les prêts"
        webUrl="https://app.numo9.ca/fr/forfaits"
        canManage
      />,
      { locale: "fr-CA" },
    );
    expect(screen.getByText("Inclus dans Finances")).toBeTruthy();
    expect(
      screen.getByText(
        "Les prêts fait partie du produit Finances. Votre forfait ne le comprend pas encore.",
      ),
    ).toBeTruthy();
    expect(screen.queryByText(/Demandez au propriétaire/)).toBeNull();
    await fireEvent.press(screen.getByRole("button", { name: "Voir les forfaits sur le Web" }));
    expect(spy).toHaveBeenCalledWith("https://app.numo9.ca/fr/forfaits");
    spy.mockRestore();
  });
});

describe("Sheet", () => {
  test("modal region, header, close button, Android back closes", async () => {
    const onClose = jest.fn();
    await renderWithProviders(
      <Sheet visible title="Choose an account" onClose={onClose} testID="sheet">
        <RNText>content</RNText>
      </Sheet>,
      { fontScale: 2 },
    );
    expect(screen.getByRole("header", { name: "Choose an account" })).toBeTruthy();
    await fireEvent.press(screen.getByRole("button", { name: "Close" }));
    expect(onClose).toHaveBeenCalledTimes(1);
    await fireEvent(screen.getByTestId("sheet", hidden), "requestClose");
    expect(onClose).toHaveBeenCalledTimes(2);
  });
});
