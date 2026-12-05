import { defineMessages } from "@/i18n";

/** "Constants in use" panel (N-01-T07): payroll settings and run review. */
export const cm = defineMessages({
  settingsTitle: {
    id: "payroll.constants.settingsTitle",
    defaultMessage: "Payroll settings",
    description: "Heading of the Payroll settings page",
  },
  title: {
    id: "payroll.constants.title",
    defaultMessage: "Constants in use",
    description: "Heading of the panel showing the statutory payroll figures in force",
  },
  intro: {
    id: "payroll.constants.intro",
    defaultMessage:
      "The CPP, EI and income tax figures payroll uses on a pay date. They come from the CRA tables the Platform Owner activated and can't be edited here.",
    description: "Explanation under the panel heading",
  },
  payDate: {
    id: "payroll.constants.payDate",
    defaultMessage: "Pay date",
    description: "Label of the pay date field",
  },
  province: {
    id: "payroll.constants.province",
    defaultMessage: "Province or territory of employment",
    description: "Label of the province select",
  },
  organisationProvince: {
    id: "payroll.constants.organisationProvince",
    defaultMessage: "The organisation's province",
    description: "Province select option: use the organisation's province",
  },
  edition: {
    id: "payroll.constants.edition",
    defaultMessage: "{edition}, in force from {date} (tax year {year})",
    description: "Which CRA edition the figures come from",
  },
  loading: {
    id: "payroll.constants.loading",
    defaultMessage: "Loading the payroll tables…",
    description: "Shown while the constants load",
  },
  unavailable: {
    id: "payroll.constants.unavailable",
    defaultMessage: "The payroll tables can't be shown right now. Try again in a moment.",
    description: "Error when the constants can't be loaded",
  },
  pensionGroup: {
    id: "payroll.constants.pensionGroup",
    defaultMessage: "{plan} (pension plan)",
    description: "Group heading: CPP or QPP figures",
  },
  pensionRate: {
    id: "payroll.constants.pensionRate",
    defaultMessage: "Contribution rate (employee and employer)",
    description: "CPP / QPP rate",
  },
  ympe: {
    id: "payroll.constants.ympe",
    defaultMessage: "Maximum pensionable earnings (YMPE)",
    description: "Year's maximum pensionable earnings",
  },
  exemption: {
    id: "payroll.constants.exemption",
    defaultMessage: "Basic exemption",
    description: "CPP / QPP annual basic exemption",
  },
  maxContribution: {
    id: "payroll.constants.maxContribution",
    defaultMessage: "Maximum contribution",
    description: "Maximum annual employee contribution",
  },
  secondRate: {
    id: "payroll.constants.secondRate",
    defaultMessage: "{plan}2 rate (earnings above the YMPE)",
    description: "CPP2 / QPP2 rate",
  },
  yampe: {
    id: "payroll.constants.yampe",
    defaultMessage: "Additional maximum pensionable earnings (YAMPE)",
    description: "Year's additional maximum pensionable earnings",
  },
  secondMax: {
    id: "payroll.constants.secondMax",
    defaultMessage: "{plan}2 maximum contribution",
    description: "Maximum CPP2 / QPP2 contribution",
  },
  eiGroup: {
    id: "payroll.constants.eiGroup",
    defaultMessage: "Employment Insurance",
    description: "Group heading: EI figures",
  },
  eiRate: {
    id: "payroll.constants.eiRate",
    defaultMessage: "Employee premium rate",
    description: "EI employee premium rate",
  },
  mie: {
    id: "payroll.constants.mie",
    defaultMessage: "Maximum insurable earnings",
    description: "EI maximum insurable earnings",
  },
  eiMax: {
    id: "payroll.constants.eiMax",
    defaultMessage: "Maximum employee premium",
    description: "Maximum annual EI premium",
  },
  eiEmployer: {
    id: "payroll.constants.eiEmployer",
    defaultMessage: "Employer premium",
    description: "Label of the employer EI multiplier",
  },
  eiEmployerValue: {
    id: "payroll.constants.eiEmployerValue",
    defaultMessage: "{multiplier} × the employee premium",
    description: "Employer EI premium as a multiple of the employee premium",
  },
  qpipGroup: {
    id: "payroll.constants.qpipGroup",
    defaultMessage: "Quebec Parental Insurance Plan (QPIP)",
    description: "Group heading: QPIP figures (Quebec only)",
  },
  qpipEmployee: {
    id: "payroll.constants.qpipEmployee",
    defaultMessage: "Employee rate",
    description: "QPIP employee rate",
  },
  qpipEmployer: {
    id: "payroll.constants.qpipEmployer",
    defaultMessage: "Employer rate",
    description: "QPIP employer rate",
  },
  qpipMax: {
    id: "payroll.constants.qpipMax",
    defaultMessage: "Maximum insurable earnings",
    description: "QPIP maximum insurable earnings",
  },
  taxGroup: {
    id: "payroll.constants.taxGroup",
    defaultMessage: "Income tax",
    description: "Group heading: income tax figures",
  },
  federalBpa: {
    id: "payroll.constants.federalBpa",
    defaultMessage: "Federal basic personal amount",
    description: "Federal basic personal amount (maximum)",
  },
  cea: {
    id: "payroll.constants.cea",
    defaultMessage: "Canada employment amount",
    description: "Canada employment amount",
  },
  federalRate: {
    id: "payroll.constants.federalRate",
    defaultMessage: "Lowest federal rate",
    description: "Rate of the first federal tax bracket",
  },
  provincialBpa: {
    id: "payroll.constants.provincialBpa",
    defaultMessage: "{province} basic personal amount",
    description: "Provincial basic personal amount",
  },
  provincialRate: {
    id: "payroll.constants.provincialRate",
    defaultMessage: "Lowest {province} rate",
    description: "Rate of the first provincial tax bracket",
  },
});
