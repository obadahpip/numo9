/**
 * Icon (Y-01-T06). Decorative by default (hidden from screen readers — the text next to it says
 * the same); pass `accessibilityLabel` when the icon alone carries meaning. Sizes follow the
 * phone's text size so icons stay in proportion with their labels.
 */
import Svg, { Path } from "react-native-svg";

import { scaled, useTheme } from "@/theme";

import { ICONS, type IconName, type IconPaths } from "./paths";

export interface IconProps {
  name: IconName;
  /** Base size in pt at 100 % text size; default 20. */
  size?: number;
  color?: string;
  /** Scale with the phone's font size (default true). */
  scaleWithText?: boolean;
  accessibilityLabel?: string;
  testID?: string;
}

export function Icon({
  name,
  size = 20,
  color,
  scaleWithText = true,
  accessibilityLabel,
  testID,
}: IconProps) {
  const theme = useTheme();
  const px = scaleWithText ? scaled(size, theme.fontScale) : size;
  const stroke = color ?? theme.colors.text.default;
  const paths: IconPaths = ICONS[name];
  const label = accessibilityLabel
    ? { accessible: true, accessibilityRole: "image" as const, accessibilityLabel }
    : {
        accessible: false,
        accessibilityElementsHidden: true,
        importantForAccessibility: "no-hide-descendants" as const,
      };
  return (
    <Svg
      width={px}
      height={px}
      viewBox="0 0 24 24"
      fill="none"
      testID={testID ?? `icon-${name}`}
      {...label}
    >
      {paths.stroke.map((d) => (
        <Path
          key={d}
          d={d}
          stroke={stroke}
          strokeWidth={2}
          strokeLinecap="round"
          strokeLinejoin="round"
          fill="none"
        />
      ))}
      {paths.filled?.map((d) => (
        <Path key={d} d={d} fill={stroke} />
      ))}
    </Svg>
  );
}

export { ICONS, type IconName };
