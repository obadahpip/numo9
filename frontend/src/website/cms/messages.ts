import { defineMessages } from "@/i18n";

/** Strings of the CMS page frame (Q-03-T08 preview banner; Q-03-T13 block renderer). */
export const cmsMessages = defineMessages({
  previewBanner: {
    id: "website.cms.preview.banner",
    defaultMessage:
      "Preview: version {version}, not published yet. Visitors still see the published page.",
    description: "Banner on a CMS page opened from the editor's Preview link",
  },
  previewExit: {
    id: "website.cms.preview.exit",
    defaultMessage: "Leave preview",
    description: "Link that turns preview mode off",
  },
});
