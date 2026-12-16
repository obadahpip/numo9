/**
 * ScreenReaderHeading (Y-02-T48): the screen's name as a heading for VoiceOver / TalkBack only, on
 * screens whose visible header is the shell's (organisation, search, bell) rather than a title —
 * the rotor's "Headings" and the first swipe then say where the person is. Not drawn.
 */
import { View } from "react-native";

import { Text } from "@/theme";

export function ScreenReaderHeading({ label, testID }: { label: string; testID?: string }) {
  return (
    <View
      pointerEvents="none"
      testID={testID}
      style={{ position: "absolute", top: 0, left: 0, width: 1, height: 1, overflow: "hidden" }}
    >
      <Text accessibilityRole="header" style={{ color: "transparent" }}>
        {label}
      </Text>
    </View>
  );
}
