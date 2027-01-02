import { NAV_ICONS, type NavIconName } from "../shell/icons";
import { NAV_TONES } from "./tones";

/** A module's icon on a tile in the module's colour: the sidebar, a card of that module. */
export function NavTile({ icon }: { icon?: NavIconName }) {
  const Glyph = icon ? NAV_ICONS[icon] : undefined;
  return (
    <span aria-hidden="true" data-tone={icon ? NAV_TONES[icon] : "slate"} className="n9-tile">
      {Glyph ? <Glyph /> : <span className="size-1.5 rounded-full bg-current" />}
    </span>
  );
}
