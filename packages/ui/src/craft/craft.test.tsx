import { fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { createRef, useRef, useState } from "react";
import { vi } from "vitest";

import { GrowDialog } from "../primitives/GrowDialog";
import { TabStrip } from "../primitives/TabStrip";
import { FullPage } from "../states/FullPage";
import { expectNoAxeViolations } from "../test/axe";
import { IconSwap } from "./IconSwap";
import { NoteStrip, type StripNote } from "./NoteStrip";
import { RollingText } from "./RollingText";
import { give, RubberRail, take, type RubberRailHandle } from "./RubberRail";
import { NAV_TONES, PRODUCT_TONES, TONES } from "./tones";
import { useStage } from "./useStage";

const notes: StripNote[] = [
  {
    key: "sales",
    tone: "green",
    icon: <svg aria-hidden="true" />,
    title: "Accounting",
    face: "$24,645.30 owed to you",
    paper: <a href="#invoices">All invoices</a>,
  },
  {
    key: "tax",
    tone: "violet",
    icon: <svg aria-hidden="true" />,
    title: "Tax",
    face: "$511.55 to pay",
    paper: <a href="#returns">All returns</a>,
  },
];

describe("tones (Z-03)", () => {
  it("gives every sidebar section and product one of the seven tones", () => {
    for (const tone of [...Object.values(NAV_TONES), ...Object.values(PRODUCT_TONES)]) {
      expect(TONES).toContain(tone);
    }
    expect(PRODUCT_TONES).toEqual({
      accounting: NAV_TONES.accounting,
      tax: NAV_TONES.tax,
      payroll: NAV_TONES.payroll,
      inventory: NAV_TONES.inventory,
      finance: NAV_TONES.finance,
    });
  });
});

describe("NoteStrip (Z-03)", () => {
  function Strip({ start = null, ...rest }: { start?: string | null; size?: "web" }) {
    const [open, setOpen] = useState<string | null>(start);
    return (
      <NoteStrip label="Products" notes={notes} open={open} onOpenChange={setOpen} {...rest} />
    );
  }

  it("opens the note you press, closes it on the next press and opens one at a time", async () => {
    const user = userEvent.setup();
    const { container } = render(<Strip />);
    const sales = screen.getByRole("button", { name: "Accounting" });
    const tax = screen.getByRole("button", { name: "Tax" });
    expect(sales).toHaveAttribute("aria-expanded", "false");
    expect(sales).toHaveAccessibleDescription("$24,645.30 owed to you");
    await user.click(sales);
    expect(sales).toHaveAttribute("aria-expanded", "true");
    await user.click(tax);
    expect(sales).toHaveAttribute("aria-expanded", "false");
    expect(tax).toHaveAttribute("aria-expanded", "true");
    await user.click(tax);
    expect(tax).toHaveAttribute("aria-expanded", "false");
    await expectNoAxeViolations(container);
  });

  it("tells which note the pointer or the focus reached, to load its paper in time", async () => {
    const user = userEvent.setup();
    const onReach = vi.fn();
    render(
      <NoteStrip
        label="Products"
        notes={notes}
        open={null}
        onOpenChange={vi.fn()}
        onReach={onReach}
      />,
    );
    await user.tab();
    expect(onReach).toHaveBeenCalledWith("sales");
  });

  it("a note that leads somewhere: a tap opens it first, the next one follows the link", () => {
    const onOpenChange = vi.fn();
    const linked = notes.map((note) => ({ ...note, href: `#${note.key}` }));
    const strip = (open: string | null) => (
      <NoteStrip
        label="Products"
        notes={linked}
        open={open}
        onOpenChange={onOpenChange}
        size="web"
      />
    );
    const { rerender } = render(strip("sales"));
    const tax = screen.getByRole("link", { name: "Tax" });
    fireEvent.pointerDown(tax);
    expect(fireEvent.click(tax, { detail: 1 })).toBe(false); // the link is held back
    expect(onOpenChange).toHaveBeenLastCalledWith("tax");
    rerender(strip("tax"));
    fireEvent.pointerDown(tax);
    expect(fireEvent.click(tax, { detail: 1 })).toBe(true);
    // Enter on a focused note follows at once.
    rerender(strip("sales"));
    expect(fireEvent.click(tax, { detail: 0 })).toBe(true);
  });

  it("website size: a resting mouse opens a note, and the focus does at once", async () => {
    const user = userEvent.setup();
    render(<Strip start="sales" size="web" />);
    const tax = document.querySelector<HTMLElement>('[data-note="tax"]')!;
    await user.hover(tax);
    expect(tax).toHaveAttribute("data-open", "false"); // passing over opens nothing
    await vi.waitFor(() => expect(tax).toHaveAttribute("data-open", "true"));
    await user.tab();
    expect(document.querySelector('[data-note="sales"]')).toHaveAttribute("data-open", "true");
  });
});

describe("RollingText and IconSwap (Z-03)", () => {
  it("reads as plain text; only the eye sees the columns", () => {
    const { container, rerender } = render(
      <RollingText value="$1,930.35" textProps={{ id: "total" }} />,
    );
    expect(document.getElementById("total")).toHaveTextContent(/^\$1,930\.35$/);
    const columns = () =>
      [...container.querySelectorAll("[data-digit]")].map((e) => e.getAttribute("data-digit"));
    expect(columns()).toEqual(["1", "9", "3", "0", "3", "5"]);
    expect(container.querySelector(".n9-roll")).toHaveAttribute("aria-hidden", "true");
    rerender(<RollingText value="$930.35" />);
    expect(columns()).toEqual(["9", "3", "0", "3", "5"]);
  });

  it("keeps both icons in one place and out of the accessible name", () => {
    render(
      <button type="button">
        <IconSwap on from={<span>open</span>} to={<span>close</span>} />
        Create
      </button>,
    );
    expect(screen.getByRole("button", { name: "Create" })).toBeInTheDocument();
    expect(document.querySelector(".n9-swap")).toHaveAttribute("data-on", "true");
  });
});

describe("RubberRail (Z-03)", () => {
  it("gives less with every pixel past the edge, and never the whole strip", () => {
    const steps = [0, 40, 80, 160, 320, 5000].map((pull) => give(pull, 400));
    expect(steps[0]).toBe(0);
    for (let i = 1; i < steps.length; i++) expect(steps[i]).toBeGreaterThan(steps[i - 1]!);
    expect(steps[1]!).toBeLessThan(40);
    expect(steps[2]! - steps[1]!).toBeLessThan(steps[1]! - steps[0]!);
    expect(steps.at(-1)).toBeLessThan(400);
    expect(take(give(120, 400), 400)).toBeCloseTo(120, 6);
  });

  it("is a list when asked, keeps its items pressable and does not move while locked", async () => {
    const user = userEvent.setup();
    const press = vi.fn();
    const handle = createRef<RubberRailHandle>();
    render(
      <RubberRail list locked handle={handle}>
        <li>
          <button type="button" onClick={press}>
            Jan 8
          </button>
        </li>
      </RubberRail>,
    );
    await user.click(within(screen.getByRole("list")).getByRole("button", { name: "Jan 8" }));
    expect(press).toHaveBeenCalledTimes(1);
    expect(handle.current).toMatchObject({
      nudge: expect.any(Function),
      reveal: expect.any(Function),
      settle: expect.any(Function),
    });
  });
});

describe("GrowDialog (Z-03)", () => {
  it("opens from its trigger, traps the focus, closes with Esc and gives the focus back", async () => {
    const user = userEvent.setup();
    function Search() {
      const [open, setOpen] = useState(false);
      return (
        <GrowDialog
          open={open}
          onOpenChange={setOpen}
          title="Search"
          trigger={<button type="button">Search or jump to…</button>}
        >
          <input aria-label="Search everything" />
        </GrowDialog>
      );
    }
    render(<Search />);
    const trigger = screen.getByRole("button", { name: "Search or jump to…" });
    await user.click(trigger);
    expect(screen.getByRole("dialog", { name: "Search" })).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: "Search everything" })).toHaveFocus();
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(trigger).toHaveFocus();
  });
});

describe("TabStrip (Z-03)", () => {
  it("moves and chooses with the arrows, Home and End, past a tab that is off", async () => {
    const user = userEvent.setup();
    function Tabs() {
      const [value, setValue] = useState("all");
      return (
        <>
          <TabStrip
            label="Status"
            idBase="status"
            panelId="rows"
            value={value}
            onChange={setValue}
            items={[
              { value: "all", label: "All", count: 7 },
              { value: "draft", label: "Draft", disabled: true },
              { value: "due", label: "Overdue", count: 3, attention: true },
            ]}
          />
          <div id="rows" role="tabpanel" aria-labelledby={`status-tab-${value}`}>
            {value}
          </div>
        </>
      );
    }
    const { container } = render(<Tabs />);
    const all = screen.getByRole("tab", { name: "All 7" });
    const due = screen.getByRole("tab", { name: "Overdue 3" });
    await user.click(all);
    await user.keyboard("{ArrowRight}");
    expect(due).toHaveAttribute("aria-selected", "true");
    expect(due).toHaveFocus();
    await user.keyboard("{ArrowRight}");
    expect(all).toHaveFocus();
    await user.keyboard("{End}");
    expect(due).toHaveFocus();
    await user.keyboard("{Home}");
    expect(all).toHaveAttribute("aria-selected", "true");
    await expectNoAxeViolations(container);
  });
});

describe("useStage (Z-03)", () => {
  function Stage({ active, onLeave }: { active: boolean; onLeave?: () => void }) {
    const focus = useRef<HTMLDivElement>(null);
    useStage(focus, active, onLeave);
    return (
      <div data-shell="root">
        <nav>Menu</nav>
        <main>
          <p>Other rows</p>
          <div ref={focus}>Open row</div>
          <div data-stage-mate="">Its details</div>
        </main>
      </div>
    );
  }

  it("dims what is around the focus, not what belongs to it, and puts it back", async () => {
    const { rerender } = render(<Stage active />);
    const dimmed = () => [...document.querySelectorAll("[data-dimmed]")].map((e) => e.textContent);
    await vi.waitFor(() => expect(dimmed()).toEqual(["Menu", "Other rows"]));
    expect(screen.getByText("Menu")).toHaveAttribute("inert"); // nor can Tab reach it
    expect(screen.getByText("Its details")).not.toHaveAttribute("inert");
    rerender(<Stage active={false} />);
    expect(dimmed()).toEqual([]);
    expect(document.querySelector("[inert]")).toBeNull();
  });

  it("a press on what stepped back leaves instead of pressing it", () => {
    const onLeave = vi.fn();
    render(<Stage active onLeave={onLeave} />);
    fireEvent.pointerDown(screen.getByText("Its details"));
    expect(onLeave).not.toHaveBeenCalled();
    fireEvent.pointerDown(screen.getByText("Menu"));
    expect(onLeave).toHaveBeenCalledTimes(1);
  });
});

describe("FullPage (Z-03)", () => {
  it("is the page's main landmark in the tone asked for", async () => {
    const { container } = render(
      <FullPage tone="green" aria-labelledby="title">
        <h1 id="title">Choose an organisation</h1>
      </FullPage>,
    );
    const main = screen.getByRole("main", { name: "Choose an organisation" });
    expect(main).toHaveAttribute("data-tone", "green");
    await expectNoAxeViolations(container);
  });
});
