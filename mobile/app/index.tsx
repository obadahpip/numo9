import { View } from "react-native";

import { Text, useTheme } from "@/ui";

export default function Index() {
  const theme = useTheme();
  return (
    <View
      style={{
        flex: 1,
        alignItems: "center",
        justifyContent: "center",
        backgroundColor: theme.colors.surface.default,
      }}
    >
      <Text variant="title">Numo9</Text>
    </View>
  );
}
