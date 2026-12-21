/** Page templates (Z-02-T03): headers, sections, record parts, layouts, wizard, segmented control. */
export { PageHeader, PageSection, type PageHeaderProps, type PageSectionProps } from "./PageHeader";
export {
  ActivityTimeline,
  DescriptionList,
  KeyFigures,
  type ActivityTimelineProps,
  type DescriptionItem,
  type DescriptionListProps,
  type KeyFigure,
  type KeyFiguresProps,
  type TimelineEvent,
} from "./RecordParts";
export {
  FormPage,
  FormSection,
  ListPage,
  RecordPage,
  ReportWorkspace,
  SettingsLayout,
  type FormPageProps,
  type FormSectionProps,
  type ListPageProps,
  type RecordPageProps,
  type ReportWorkspaceProps,
  type SettingsLayoutProps,
  type SettingsNavGroup,
  type SettingsNavItem,
} from "./Layouts";
export {
  SegmentedControl,
  type SegmentedControlProps,
  type SegmentedOption,
} from "./SegmentedControl";
export {
  Stepper,
  WizardPage,
  type StepperProps,
  type WizardPageProps,
  type WizardStep,
} from "./Wizard";
