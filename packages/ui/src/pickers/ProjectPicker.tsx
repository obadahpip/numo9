"use client";

import { forwardRef } from "react";

import { Combobox, type ComboboxOption, type ComboboxProps } from "../primitives/Combobox";

/** A project as the line-grid picker takes it (J-01-T08). */
export interface PickerProject {
  id: string;
  code: string;
  name: string;
  status: "active" | "on_hold" | "completed" | "archived";
  /** The customer's name; empty for an internal project. */
  customer?: string | null;
}

/** Projects a line may take: active and on hold (completed and archived take no new lines). */
export function projectOffered(project: PickerProject): boolean {
  return project.status === "active" || project.status === "on_hold";
}

export interface ProjectPickerProps extends Omit<
  ComboboxProps,
  "options" | "value" | "onChange" | "filter"
> {
  projects: readonly PickerProject[];
  value: string | null;
  onChange: (projectId: string | null, project: PickerProject | null) => void;
  /** Badge of an on-hold project (i18n): "On hold". */
  onHoldLabel?: string;
}

/**
 * Project picker of the document and journal lines (J-01-T08): searchable by code, name or
 * customer ("RENO", "kitchen", "Birchwood"). Only active and on-hold projects are offered; a line
 * that already has a completed or archived project keeps showing it (disabled), so the value is
 * never lost.
 */
export const ProjectPicker = forwardRef<HTMLInputElement, ProjectPickerProps>(
  function ProjectPicker({ projects, value, onChange, onHoldLabel, ...props }, ref) {
    const options: ComboboxOption[] = projects
      .filter((project) => projectOffered(project) || project.id === value)
      .map((project) => ({
        value: project.id,
        label: `${project.code} ${project.name}`,
        description: project.customer || undefined,
        keywords: project.customer ?? "",
        disabled: !projectOffered(project),
        badge:
          project.status === "on_hold" && onHoldLabel
            ? { label: onHoldLabel, tone: "warning" as const }
            : undefined,
      }));
    return (
      <Combobox
        ref={ref}
        {...props}
        options={options}
        value={value}
        onChange={(id) => onChange(id, projects.find((project) => project.id === id) ?? null)}
      />
    );
  },
);
