// Y-01-T20: placeholders for the search feature — the feature agent replaces each export with
// the real screen (same name, same file or a new one re-exported here); the routes in app/
// import from "@/features/search" and need no change.
import { PlaceholderScreen } from "@/features/shell/PlaceholderScreen";

/** Y-02 global search (route /search). */
export function SearchScreen() {
  return <PlaceholderScreen screen="search" icon="search" />;
}
