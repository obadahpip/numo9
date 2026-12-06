/**
 * Plugs the CMS into the website's content seam (Q-01-T10). Imported for its side effect by every
 * website page that reads content, so the source is in place before the page renders.
 */
import { cmsContent } from "./cms";
import { registerContentSource } from "./index";

registerContentSource(cmsContent);
