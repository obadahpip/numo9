import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";

import { chartAccounts, sampleTaxCodes } from "../pickers/fixtures";
import type { PickerProject } from "../pickers/ProjectPicker";
import { ToastProvider } from "../primitives/Toast";
import { DocumentLines, newDocumentLine, pasteRows, type DocumentGridLine } from "./DocumentLines";
import { documentLabels } from "./fixtures";

const PROJECTS: PickerProject[] = [
  {
    id: "p1",
    code: "RENO-24",
    name: "Kitchen renovation",
    status: "active",
    customer: "Birchwood",
  },
  { id: "p2", code: "REL-02", name: "Relocation office", status: "on_hold", customer: null },
  { id: "p3", code: "FIT-07", name: "Store fit-out", status: "completed", customer: "Cedar" },
];

function Editor({ withProjects = true }: { withProjects?: boolean }) {
  const [lines, setLines] = useState<DocumentGridLine[]>([{ ...newDocumentLine(), id: "l1" }]);
  return (
    <ToastProvider labels={{ region: "Notifications", close: "Close" }}>
      <DocumentLines
        lines={lines}
        onChange={setLines}
        side="purchase"
        date="2026-11-04"
        accounts={chartAccounts}
        taxCodes={sampleTaxCodes}
        labels={{
          ...documentLabels,
          project: "Project",
          noProjects: "No matching projects",
          projectOnHold: "On hold",
        }}
        locale="en-CA"
        projects={withProjects ? PROJECTS : undefined}
      />
      <output data-testid="project">{lines[0]?.project ?? ""}</output>
    </ToastProvider>
  );
}

describe("DocumentLines project column (J-01-T08)", () => {
  it("is hidden by default and the column chooser shows it", async () => {
    const user = userEvent.setup();
    render(<Editor />);
    expect(screen.queryByRole("columnheader", { name: "Project" })).toBeNull();
    await user.click(screen.getByRole("button", { name: "Columns" }));
    const choice = screen.getByRole("checkbox", { name: "Project" });
    expect(choice).not.toBeChecked();
    await user.click(choice);
    expect(screen.getByRole("columnheader", { name: "Project" })).toBeInTheDocument();
  });

  it("picks a project by code; completed projects aren't offered", async () => {
    const user = userEvent.setup();
    render(<Editor />);
    await user.click(screen.getByRole("button", { name: "Columns" }));
    await user.click(screen.getByRole("checkbox", { name: "Project" }));
    await user.keyboard("{Escape}");
    const picker = screen.getByRole("combobox", { name: /Project/ });
    await user.type(picker, "FIT");
    expect(screen.queryByRole("option", { name: /FIT-07/ })).toBeNull();
    await user.clear(picker);
    await user.type(picker, "reno");
    await user.click(await screen.findByRole("option", { name: /RENO-24 Kitchen renovation/ }));
    expect(screen.getByTestId("project")).toHaveTextContent("p1");
  });

  it("without projects there is no Project column at all", async () => {
    const user = userEvent.setup();
    render(<Editor withProjects={false} />);
    await user.click(screen.getByRole("button", { name: "Columns" }));
    expect(screen.queryByRole("checkbox", { name: "Project" })).toBeNull();
  });

  it("pasted project codes are matched among the offered projects", () => {
    const pasted = pasteRows(
      [["RENO-24"], ["FIT-07"]],
      0,
      ["project"],
      [{ ...newDocumentLine(), id: "a" }],
      {
        side: "purchase",
        date: "2026-11-04",
        accounts: chartAccounts,
        taxCodes: sampleTaxCodes,
        locale: "en-CA",
        projects: PROJECTS,
      },
    );
    expect(pasted.lines.map((l) => l.project)).toEqual(["p1", null]);
    expect(Object.values(pasted.invalid)).toEqual([["project"]]);
  });
});
