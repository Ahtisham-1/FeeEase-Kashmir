import { Tabs } from "expo-router";
import { SymbolView } from "expo-symbols";
import type { ComponentProps } from "react";
import { Pressable, StyleSheet, Text, View } from "react-native";
import { useAuth } from "@/src/context/AuthContext";
import { SchoolDataProvider } from "@/src/context/SchoolDataContext";
import { COLORS, RADII, SPACING } from "@/src/theme/tokens";

type ParentTabBarProps = Parameters<
  NonNullable<ComponentProps<typeof Tabs>["tabBar"]>
>[0];

export const unstable_settings = {
  initialRouteName: "index",
};

const DOCK_ORDER = ["fees", "connect", "index", "history", "pay"] as const;

const DOCK_CONFIG: Record<
  string,
  {
    label: string;
    ariaLabel: string;
    isCenter: boolean;
    icon: { ios: string; android: string; web: string };
  }
> = {
  fees: {
    label: "Fees",
    ariaLabel: "Fee details",
    isCenter: false,
    icon: { ios: "creditcard.fill", android: "credit_card", web: "credit_card" },
  },
  connect: {
    label: "School",
    ariaLabel: "Connect school",
    isCenter: false,
    icon: { ios: "building.2.fill", android: "school", web: "school" },
  },
  index: {
    label: "Home",
    ariaLabel: "Home",
    isCenter: true,
    icon: { ios: "house.fill", android: "home", web: "home" },
  },
  history: {
    label: "History",
    ariaLabel: "Payment history",
    isCenter: false,
    icon: { ios: "doc.text.fill", android: "receipt_long", web: "receipt_long" },
  },
  pay: {
    label: "Pay",
    ariaLabel: "Submit payment",
    isCenter: false,
    icon: { ios: "wallet.bifold.fill", android: "wallet", web: "wallet" },
  },
};

function ParentTabDock({
  state,
  emitter,
  navigateToTab,
  insets,
}: ParentTabBarProps) {
  return (
    <View
      style={[
        styles.dockBar,
        { paddingBottom: Math.max(insets.bottom, 8) },
      ]}
    >
      <View style={styles.dockRow}>
        {DOCK_ORDER.map((routeName) => {
          const routeIndex = state.routes.findIndex((r) => r.name === routeName);
          if (routeIndex === -1) return null;
          const route = state.routes[routeIndex];
          const config = DOCK_CONFIG[routeName];
          if (!config) return null;

          const isFocused = state.index === routeIndex;

          const onPress = () => {
            const event = emitter.emit({
              type: "tabPress",
              target: route.key,
              canPreventDefault: true,
            });
            if (!isFocused && !event.defaultPrevented) {
              navigateToTab(route.key);
            }
          };

          return (
            <Pressable
              key={route.key}
              accessibilityRole="tab"
              accessibilityLabel={config.ariaLabel}
              accessibilityState={{ selected: isFocused }}
              hitSlop={4}
              onPress={onPress}
              style={styles.dockItem}
            >
              <View
                style={[
                  styles.dockCircle,
                  config.isCenter && styles.dockCircleCenter,
                  isFocused
                    ? styles.dockCircleActive
                    : styles.dockCircleInactive,
                  config.isCenter && !isFocused && styles.dockCircleCenterShadow,
                ]}
              >
                <SymbolView
                  name={config.icon as React.ComponentProps<typeof SymbolView>["name"]}
                  tintColor={isFocused ? COLORS.white : COLORS.textLabel}
                  size={config.isCenter ? 24 : 18}
                />
              </View>
              <Text
                style={[
                  styles.dockLabel,
                  isFocused ? styles.dockLabelActive : styles.dockLabelInactive,
                ]}
                numberOfLines={1}
              >
                {config.label}
              </Text>
            </Pressable>
          );
        })}
      </View>
    </View>
  );
}

function HeaderBrand() {
  return (
    <View style={styles.brandRow}>
      <View style={styles.brandMark}>
        <SymbolView
          name={{
            ios: "building.2.fill",
            android: "school",
            web: "school",
          }}
          tintColor={COLORS.white}
          size={17}
        />
      </View>
      <Text style={styles.brandText}>FeeEase</Text>
    </View>
  );
}

export default function TabLayout() {
  const { logout } = useAuth();

  return (
    <SchoolDataProvider>
      <Tabs
        tabBar={(props) => <ParentTabDock {...props} />}
        screenOptions={{
          headerStyle: {
            backgroundColor: COLORS.cardBg,
            borderBottomWidth: 1,
            borderBottomColor: COLORS.border,
            shadowOpacity: 0,
            elevation: 0,
          },
          headerTitle: () => <HeaderBrand />,
          headerTitleAlign: "left",
          headerRight: () => (
            <Pressable
              accessibilityRole="button"
              accessibilityLabel="Sign out"
              hitSlop={8}
              onPress={() => {
                void logout().catch(() => {});
              }}
              style={({ pressed }) => [
                styles.signOutBtn,
                pressed && styles.signOutBtnPressed,
              ]}
            >
              <Text style={styles.signOutText}>Sign Out</Text>
            </Pressable>
          ),
        }}
      >
        <Tabs.Screen name="fees" options={{ title: "Fee Details" }} />
        <Tabs.Screen name="connect" options={{ title: "Connect School" }} />
        <Tabs.Screen name="index" options={{ title: "FeeEase" }} />
        <Tabs.Screen name="history" options={{ title: "Payment History" }} />
        <Tabs.Screen name="pay" options={{ title: "Submit Payment" }} />
      </Tabs>
    </SchoolDataProvider>
  );
}

const styles = StyleSheet.create({
  brandRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: 10,
  },
  brandMark: {
    width: 32,
    height: 32,
    borderRadius: RADII.sm,
    backgroundColor: COLORS.emeraldPrimary,
    alignItems: "center",
    justifyContent: "center",
  },
  brandText: {
    fontSize: 19,
    fontWeight: "600",
    color: COLORS.textPrimary,
    letterSpacing: -0.4,
  },
  signOutBtn: {
    marginRight: SPACING.lg,
    height: 32,
    paddingHorizontal: SPACING.md,
    borderRadius: RADII.sm,
    borderWidth: 1,
    borderColor: COLORS.border,
    backgroundColor: COLORS.cardBg,
    alignItems: "center",
    justifyContent: "center",
  },
  signOutBtnPressed: {
    backgroundColor: COLORS.surfaceMuted,
  },
  signOutText: {
    fontSize: 13,
    fontWeight: "500",
    color: COLORS.textPrimary,
  },
  dockBar: {
    backgroundColor: COLORS.cardBg,
    borderTopWidth: 1,
    borderTopColor: COLORS.border,
    overflow: "visible",
    paddingTop: 8,
  },
  dockRow: {
    flexDirection: "row",
    alignItems: "flex-end",
    justifyContent: "space-around",
    paddingHorizontal: SPACING.sm,
    overflow: "visible",
  },
  dockItem: {
    minWidth: 56,
    alignItems: "center",
    gap: 4,
    overflow: "visible",
  },
  dockCircle: {
    width: 44,
    height: 44,
    borderRadius: RADII.pill,
    borderWidth: 1,
    alignItems: "center",
    justifyContent: "center",
  },
  dockCircleCenter: {
    width: 56,
    height: 56,
    marginTop: -22,
    borderWidth: 4,
    borderColor: COLORS.cardBg,
  },
  dockCircleActive: {
    backgroundColor: COLORS.emeraldPrimary,
    borderColor: COLORS.emeraldPrimary,
    shadowColor: COLORS.emeraldPrimary,
    shadowOffset: { width: 0, height: 4 },
    shadowOpacity: 0.3,
    shadowRadius: 8,
    elevation: 5,
  },
  dockCircleInactive: {
    backgroundColor: COLORS.surfaceMuted,
    borderColor: COLORS.border,
  },
  dockCircleCenterShadow: {
    shadowColor: "#000000",
    shadowOffset: { width: 0, height: 2 },
    shadowOpacity: 0.1,
    shadowRadius: 6,
    elevation: 3,
  },
  dockLabel: {
    fontSize: 11,
    lineHeight: 13,
  },
  dockLabelActive: {
    fontWeight: "600",
    color: COLORS.emeraldPrimary,
  },
  dockLabelInactive: {
    fontWeight: "500",
    color: COLORS.textMuted,
  },
});
