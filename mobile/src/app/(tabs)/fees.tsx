import { router } from "expo-router";
import {
  ActivityIndicator,
  Pressable,
  RefreshControl,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { StatusBanner } from "@/src/components/common/StatusBanner";
import { FeeBreakdownCard } from "@/src/components/parent/FeeBreakdownCard";
import { useSchoolData } from "@/src/context/SchoolDataContext";
import { COLORS, RADII, SPACING } from "@/src/theme/tokens";
import { resolveActiveStudent } from "@/src/utils/feeLedgerViewModel";

export default function FeesScreen() {
  const {
    students,
    fees,
    payments,
    selectedStudentId,
    isLoading,
    isRefreshing,
    error,
    refreshData,
  } = useSchoolData();

  if (isLoading) {
    return (
      <SafeAreaView edges={["left", "right"]} style={styles.safeArea}>
        <View style={styles.centered}>
          <ActivityIndicator size="large" color={COLORS.emeraldPrimary} />
          <Text style={styles.loadingText}>Loading fee breakdown...</Text>
        </View>
      </SafeAreaView>
    );
  }

  const activeStudent = resolveActiveStudent(students, selectedStudentId);

  return (
    <SafeAreaView edges={["left", "right"]} style={styles.safeArea}>
      <ScrollView
        contentContainerStyle={styles.scrollContent}
        refreshControl={
          <RefreshControl
            refreshing={isRefreshing}
            onRefresh={() => {
              void refreshData();
            }}
            tintColor={COLORS.emeraldPrimary}
            colors={[COLORS.emeraldPrimary]}
          />
        }
      >
        {error ? (
          <View style={styles.card}>
            <View style={styles.cardBody}>
              <StatusBanner message={error} variant="error" />
              <Pressable
                accessibilityRole="button"
                accessibilityLabel="Retry loading fee breakdown"
                accessibilityState={{ busy: isRefreshing, disabled: isRefreshing }}
                disabled={isRefreshing}
                onPress={() => {
                  void refreshData();
                }}
                style={({ pressed }) => [
                  styles.retryButton,
                  pressed && styles.retryButtonPressed,
                  isRefreshing && styles.buttonDisabled,
                ]}
              >
                <Text style={styles.retryButtonText}>
                  {isRefreshing ? "Retrying..." : "Retry"}
                </Text>
              </Pressable>
            </View>
          </View>
        ) : null}

        {!error && !activeStudent ? (
          <View style={styles.card}>
            <View style={styles.cardHeader}>
              <Text accessibilityRole="header" style={styles.title}>
                Fee Breakdown
              </Text>
              <Text style={styles.subtitle}>
                Connect to your school first to view assigned fees.
              </Text>
            </View>
            <View style={styles.cardBody}>
              <Text style={styles.emptyText}>No student selected.</Text>
              <Pressable
                accessibilityRole="button"
                accessibilityLabel="Connect to your school"
                onPress={() => router.navigate("/(tabs)/connect")}
                style={({ pressed }) => [
                  styles.primaryButton,
                  pressed && styles.primaryButtonPressed,
                ]}
              >
                <Text style={styles.primaryButtonText}>
                  Connect to Your School
                </Text>
              </Pressable>
            </View>
          </View>
        ) : null}

        {activeStudent ? (
          <FeeBreakdownCard
            student={activeStudent}
            obligations={fees}
            payments={payments}
          />
        ) : null}
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safeArea: {
    flex: 1,
    backgroundColor: COLORS.bg,
  },
  centered: {
    flex: 1,
    alignItems: "center",
    justifyContent: "center",
    padding: SPACING.xl,
    gap: SPACING.md,
  },
  loadingText: {
    fontSize: 14,
    fontWeight: "500",
    color: COLORS.textSecondary,
  },
  scrollContent: {
    flexGrow: 1,
    padding: SPACING.lg,
    paddingBottom: SPACING.xl + 16,
    gap: SPACING.md,
  },
  card: {
    backgroundColor: COLORS.cardBg,
    borderColor: COLORS.border,
    borderWidth: 1,
    borderRadius: RADII.md,
    overflow: "hidden",
  },
  cardHeader: {
    paddingHorizontal: SPACING.lg,
    paddingVertical: SPACING.md,
    borderBottomWidth: 1,
    borderBottomColor: COLORS.divider,
  },
  cardBody: {
    padding: SPACING.lg,
    gap: SPACING.md,
  },
  title: {
    fontSize: 15,
    fontWeight: "600",
    color: COLORS.textPrimary,
    letterSpacing: -0.2,
  },
  subtitle: {
    marginTop: 2,
    fontSize: 12,
    color: COLORS.textMuted,
  },
  emptyText: {
    fontSize: 13,
    color: COLORS.textMuted,
    textAlign: "center",
    paddingVertical: SPACING.sm,
  },
  primaryButton: {
    minHeight: 42,
    borderRadius: RADII.sm,
    backgroundColor: COLORS.emeraldPrimary,
    alignItems: "center",
    justifyContent: "center",
  },
  primaryButtonPressed: {
    backgroundColor: COLORS.emeraldDark,
  },
  primaryButtonText: {
    color: COLORS.white,
    fontSize: 14,
    fontWeight: "600",
  },
  retryButton: {
    minHeight: 40,
    borderRadius: RADII.sm,
    borderWidth: 1,
    borderColor: COLORS.border,
    backgroundColor: COLORS.cardBg,
    alignItems: "center",
    justifyContent: "center",
  },
  retryButtonPressed: {
    backgroundColor: COLORS.surfaceMuted,
  },
  buttonDisabled: {
    opacity: 0.55,
  },
  retryButtonText: {
    color: COLORS.textPrimary,
    fontSize: 13,
    fontWeight: "500",
  },
});
