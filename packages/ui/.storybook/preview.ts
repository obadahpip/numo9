import type { Preview } from "@storybook/react";

import { i18nGlobalTypes, i18nInitialGlobals, withI18nGlobals } from "./pseudo";
import "./storybook.css";

const preview: Preview = {
  // X-01-T18: en-XA pseudo-locale and fr-CA locale for the localisation visual suite.
  globalTypes: i18nGlobalTypes,
  initialGlobals: i18nInitialGlobals,
  decorators: [withI18nGlobals],
  parameters: {
    layout: "padded",
    controls: { expanded: true },
    a11y: { element: "#storybook-root" },
    viewport: {
      viewports: {
        sm: { name: "360 (phone)", styles: { width: "360px", height: "740px" } },
        md: { name: "768 (tablet)", styles: { width: "768px", height: "1024px" } },
        lg: { name: "1024 (laptop)", styles: { width: "1024px", height: "768px" } },
        xl: { name: "1440 (desktop)", styles: { width: "1440px", height: "900px" } },
      },
    },
  },
};

export default preview;
