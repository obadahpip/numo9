"use client";

/** Client entries of the price scenario pages (H-12-T12): the list and the editor; H-12-T13 adds
 * the compare selection and the apply step. */
import { ScenarioEditor } from "./ScenarioEditor";
import { ScenarioList } from "./ScenarioList";

export function ScenarioListPage({ org }: Readonly<{ org: string }>) {
  return <ScenarioList org={org} />;
}

export function ScenarioEditorWithApply({ org, id }: Readonly<{ org: string; id: string }>) {
  return <ScenarioEditor org={org} id={id} />;
}
