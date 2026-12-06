import type { Transmitter } from "./transmitterApi";

/** Transmitter settings as the API sends them before the first save (N-08-T04). */
export function transmitter(overrides: Partial<Transmitter> = {}): Transmitter {
  return {
    transmitter_number: "",
    transmitter_type: "own",
    transmitter_name: "Maple & Pine Supply Co. Ltd.",
    language: "E",
    contact_name: "",
    contact_phone: "+14165550100",
    contact_extension: "",
    contact_email: "hr@mapleandpine.ca",
    contact_email_2: "",
    saved: false,
    number_kind: null,
    complete: false,
    missing: ["transmitter_number", "contact_name"],
    choices: {
      transmitter_type: [
        { value: "own", label: "Our own returns" },
        { value: "service_provider", label: "Returns for clients (accounting practice)" },
      ],
      language: [
        { value: "E", label: "English" },
        { value: "F", label: "French" },
      ],
    },
    ...overrides,
  };
}
