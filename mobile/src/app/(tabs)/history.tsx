import { router } from "expo-router";
import { useMemo } from "react";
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
import { useSchoolData } from "@/src/context/SchoolDataContext";
import { COLORS, RADII, SPACING } from "@/src/theme/tokens";
import { resolveActiveStudent } from "@/src/utils/feeLedgerViewModel";
import {
  buildReceiptListViewModel,
  type ReceiptTone,
} from "@/src/utils/paymentHelpers";

const RECEIPT_TONE_STYLES = {
  success: {
    card: "receiptSuccessBorder",
    amount: "amountSuccess",
    pill: "pillSuccess",
    pillText: "pillTextSuccess",
    note: "failureNote",
  },
  pending: {
    card: "receiptWarningBorder",
    amount: "amountWarning",
    pill: "pillWarning",
    pillText: "pillTextWarning",
    note: "warningNote",
  },
  warning: {
    card: "receiptWarningBorder",
    amount: "amountWarning",
    pill: "pillWarning",
    pillText: "pillTextWarning",
    note: "warningNote",
  },
  neutral: {
    card: "receiptNeutralBorder",
    amount: "amountNeutral",
    pill: "pillNeutral",
    pillText: "pillTextNeutral",
    note: "neutralNote",
  },
  danger: {
    card: "receiptFailedBorder",
    amount: "amountFailed",
    pill: "pillFailed",
    pillText: "pillTextFailed",
    note: "failureNote",
  },
} as const satisfies Record<
  ReceiptTone,
  {
    card: keyof typeof styles;
    amount: keyof typeof styles;
    pill: keyof typeof styles;
    pillText: keyof typeof styles;
    note: keyof typeof styles;
  }
>;

export default function ReceiptHistoryScreen() {
  const {
    students,
    payments,
    selectedStudentId,
    isLoading,
    isRefreshing,
    error,
    refreshData,
  } = useSchoolData();

  const activeStudent = resolveActiveStudent(students, selectedStudentId);

  const receipts = useMemo(
    () =>
      activeStudent
        ? buildReceiptListViewModel(payments, activeStudent.id)
        : [],
    [payments, activeStudent],
  );

  if (isLoading) {
    return (
      <SafeAreaView edges={["left", "right", "bottom"]} style={styles.safeArea}>
        <View style={styles.centered}>
          <ActivityIndicator size="large" color={COLORS.emeraldPrimary} />
          <Text style={styles.loadingText}>Loading receipt history...</Text>
        </View>
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView edges={["left", "right", "bottom"]} style={styles.safeArea}>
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
            <StatusBanner message={error} variant="error" />
            <Pressable
              accessibilityRole="button"
              accessibilityLabel="Retry loading payment history"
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
        ) : null}

        {!error && students.length === 0 ? (
          <View style={styles.card}>
            <View style={styles.cardHeader}>
              <Text accessibilityRole="header" style={styles.title}>
                Payment history & receipts
              </Text>
              <Text style={styles.subtitle}>
                Connect to your school first to view payment receipts.
              </Text>
            </View>
            <View style={styles.cardBody}>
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
          <View style={styles.card}>
            <View style={styles.cardHeader}>
              <Text accessibilityRole="header" style={styles.title}>
                Payment history & receipts
              </Text>
              <Text style={styles.subtitle}>
                {receipts.length}{" "}
                {receipts.length === 1 ? "transaction" : "transactions"} · newest first
              </Text>
            </View>

            {receipts.length === 0 ? (
              <Text style={styles.emptyText}>
                No transaction records found for this student.
              </Text>
            ) : (
              <View style={styles.list}>
                {receipts.map((receipt, index) => {
                  const toneStyles = RECEIPT_TONE_STYLES[receipt.tone];

                  return (
                    <View
                      key={receipt.id}
                      accessible
                      accessibilityLabel={`Receipt ${receipt.id}, ${receipt.amountFormatted}, ${receipt.statusLabel}, ${receipt.timestampFormatted}${receipt.failureNote ? `, ${receipt.failureNote}` : ""}`}
                      style={[
                        styles.receiptCard,
                        index > 0 && styles.receiptRowDivider,
                      ]}
                    >
                      <View style={styles.receiptTopRow}>
                        <Text style={styles.receiptId} numberOfLines={1}>
                          {receipt.id}
                        </Text>
                        <Text
                          style={[
                            styles.receiptAmount,
                            styles[toneStyles.amount],
                            receipt.strikeAmount && styles.amountStrikethrough,
                          ]}
                        >
                          {receipt.amountFormatted}
                        </Text>
                      </View>

                      <View style={styles.receiptBottomRow}>
                        <Text style={styles.timestampText} numberOfLines={1}>
                          {receipt.timestampFormatted}
                        </Text>
                        <View style={[styles.statusPill, styles[toneStyles.pill]]}>
                          <Text
                            style={[styles.statusPillText, styles[toneStyles.pillText]]}
                          >
                            {receipt.statusLabel}
                          </Text>
                        </View>
                      </View>

                      {receipt.failureNote ? (
                        <Text style={styles[toneStyles.note]}>
                          {receipt.failureNote}
                        </Text>
                      ) : null}
                    </View>
                  );
                })}
              </View>
            )}
          </View>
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
    fontWeight: "600",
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
  buttonDisabled: {
    opacity: 0.55,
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
  retryButtonText: {
    color: COLORS.textPrimary,
    fontSize: 13,
    fontWeight: "500",
  },
  emptyText: {
    paddingHorizontal: SPACING.lg,
    paddingVertical: SPACING.xl + 8,
    fontSize: 13.5,
    color: COLORS.textMuted,
    textAlign: "center",
  },
  list: {
    backgroundColor: COLORS.cardBg,
  },
  receiptCard: {
    paddingHorizontal: SPACING.lg,
    paddingVertical: SPACING.md,
    gap: 6,
    backgroundColor: COLORS.cardBg,
  },
  receiptRowDivider: {
    borderTopWidth: 1,
    borderTopColor: COLORS.divider,
  },
  receiptTopRow: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    gap: SPACING.sm,
  },
  receiptBottomRow: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    gap: SPACING.sm,
  },
  receiptSuccessBorder: {},
  receiptWarningBorder: {},
  receiptNeutralBorder: {},
  receiptFailedBorder: {},
  receiptId: {
    flex: 1,
    minWidth: 0,
    fontSize: 13.5,
    fontWeight: "500",
    color: COLORS.textPrimary,
    fontVariant: ["tabular-nums"],
  },
  timestampText: {
    flex: 1,
    minWidth: 0,
    fontSize: 12,
    fontWeight: "400",
    color: COLORS.textSecondary,
    fontVariant: ["tabular-nums"],
  },
  failureNote: {
    fontSize: 11.5,
    fontWeight: "500",
    color: COLORS.dangerText,
  },
  warningNote: {
    fontSize: 11.5,
    fontWeight: "500",
    color: COLORS.amberText,
  },
  neutralNote: {
    fontSize: 11.5,
    fontWeight: "500",
    color: COLORS.textSecondary,
  },
  receiptAmount: {
    fontSize: 14,
    fontWeight: "600",
    fontVariant: ["tabular-nums"],
  },
  amountSuccess: {
    color: COLORS.emeraldDark,
  },
  amountWarning: {
    color: COLORS.amberText,
  },
  amountNeutral: {
    color: COLORS.textSecondary,
  },
  amountFailed: {
    color: COLORS.dangerText,
  },
  amountStrikethrough: {
    textDecorationLine: "line-through",
  },
  statusPill: {
    borderWidth: 1,
    borderRadius: RADII.pill,
    paddingHorizontal: SPACING.sm + 2,
    paddingVertical: 3,
  },
  pillSuccess: {
    backgroundColor: COLORS.emeraldLight,
    borderColor: COLORS.emeraldBorder,
  },
  pillWarning: {
    backgroundColor: COLORS.white,
    borderColor: COLORS.amberBorder,
  },
  pillNeutral: {
    backgroundColor: COLORS.white,
    borderColor: COLORS.inputBorder,
  },
  pillFailed: {
    backgroundColor: COLORS.white,
    borderColor: COLORS.dangerBorder,
  },
  statusPillText: {
    fontSize: 11,
    fontWeight: "700",
  },
  pillTextSuccess: {
    color: COLORS.emeraldDeeper,
  },
  pillTextWarning: {
    color: COLORS.amberText,
  },
  pillTextNeutral: {
    color: COLORS.textSecondary,
  },
  pillTextFailed: {
    color: COLORS.dangerText,
  },
});
