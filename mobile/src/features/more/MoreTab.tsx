// Y-02: the More tab — the sections of sections.ts as lists of rows (title, hint, chevron); each
// row opens its screen in the stack.
import { useRouter } from "expo-router";
import { ScrollView, View } from "react-native";

import { useT } from "@/i18n";
import { Card, ListRow, Text, useTheme } from "@/ui";

import { MORE_SECTIONS } from "./sections";

export function MoreTab() {
  const theme = useTheme();
  const t = useT();
  const router = useRouter();
  return (
    <ScrollView
      testID="more-tab"
      style={{ flex: 1, backgroundColor: theme.colors.surface.subtle }}
      contentContainerStyle={{ padding: theme.space["4"], gap: theme.space["5"] }}
    >
      {MORE_SECTIONS.map((section) => (
        <View key={section.key} style={{ gap: theme.space["2"] }} testID={`more-${section.key}`}>
          <Text variant="subheading" accessibilityRole="header">
            {t(section.title)}
          </Text>
          <Card padded={false}>
            {section.entries.map((entry) => (
              <ListRow
                key={entry.key}
                testID={`more-row-${entry.key}`}
                title={t(entry.title)}
                subtitle={t(entry.hint)}
                leadingIcon={entry.icon}
                showChevron
                onPress={() => router.push(entry.href as never)}
              />
            ))}
          </Card>
        </View>
      ))}
    </ScrollView>
  );
}
