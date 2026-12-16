// Y-02-T40: a small line of a row's 12 monthly values (react-native-svg). Decorative for screen
// readers except for its label ("Revenue over the last 12 months"); the row says the figures.
import Svg, { Polyline } from "react-native-svg";

import { useTheme } from "@/ui";

export interface SparklineProps {
  values: readonly number[];
  width?: number;
  height?: number;
  label: string;
  testID?: string;
}

/** Points of the polyline, scaled to the box (a flat line in the middle when all are equal). */
export function sparkPoints(values: readonly number[], width: number, height: number): string {
  if (values.length === 0) return "";
  const min = Math.min(...values);
  const max = Math.max(...values);
  const step = values.length > 1 ? width / (values.length - 1) : 0;
  return values
    .map((value, index) => {
      const y = max === min ? height / 2 : height - ((value - min) / (max - min)) * height;
      return `${(index * step).toFixed(1)},${y.toFixed(1)}`;
    })
    .join(" ");
}

export function Sparkline({ values, width = 96, height = 28, label, testID }: SparklineProps) {
  const theme = useTheme();
  return (
    <Svg
      width={width}
      height={height + 4}
      viewBox={`0 -2 ${width} ${height + 4}`}
      accessible
      accessibilityRole="image"
      accessibilityLabel={label}
      testID={testID}
    >
      <Polyline
        points={sparkPoints(values, width, height)}
        fill="none"
        stroke={theme.colors.text.info}
        strokeWidth={2}
        strokeLinejoin="round"
        strokeLinecap="round"
      />
    </Svg>
  );
}
