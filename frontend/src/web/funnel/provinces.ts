import { defineMessages, type MessageDescriptor } from "@/i18n";

/** Canadian provinces and territories (two-letter codes, as the backend's Province choices). */
const names = defineMessages({
  AB: { id: "web.provinces.ab", defaultMessage: "Alberta", description: "Province name" },
  BC: { id: "web.provinces.bc", defaultMessage: "British Columbia", description: "Province name" },
  MB: { id: "web.provinces.mb", defaultMessage: "Manitoba", description: "Province name" },
  NB: { id: "web.provinces.nb", defaultMessage: "New Brunswick", description: "Province name" },
  NL: {
    id: "web.provinces.nl",
    defaultMessage: "Newfoundland and Labrador",
    description: "Province name",
  },
  NS: { id: "web.provinces.ns", defaultMessage: "Nova Scotia", description: "Province name" },
  NT: {
    id: "web.provinces.nt",
    defaultMessage: "Northwest Territories",
    description: "Territory name",
  },
  NU: { id: "web.provinces.nu", defaultMessage: "Nunavut", description: "Territory name" },
  ON: { id: "web.provinces.on", defaultMessage: "Ontario", description: "Province name" },
  PE: {
    id: "web.provinces.pe",
    defaultMessage: "Prince Edward Island",
    description: "Province name",
  },
  QC: { id: "web.provinces.qc", defaultMessage: "Quebec", description: "Province name" },
  SK: { id: "web.provinces.sk", defaultMessage: "Saskatchewan", description: "Province name" },
  YT: { id: "web.provinces.yt", defaultMessage: "Yukon", description: "Territory name" },
});

export type ProvinceCode = keyof typeof names;
export const PROVINCES: readonly { code: ProvinceCode; name: MessageDescriptor }[] = (
  Object.keys(names) as ProvinceCode[]
).map((code) => ({ code, name: names[code] }));
