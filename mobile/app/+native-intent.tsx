// Y-01-T28: incoming system URLs (numo9://, universal links, App Links) → app routes.
import { redirectLink } from "@/links";

export function redirectSystemPath({ path }: { path: string; initial: boolean }): string {
  return redirectLink(path);
}
