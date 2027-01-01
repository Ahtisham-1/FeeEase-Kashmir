import { useMemo } from "react";
import { StyleSheet, Text, View } from "react-native";
import { StatusBanner } from "@/src/components/common/StatusBanner";
import { COLORS, RADII, SPACING } from "@/src/theme/tokens";
import type { FeeObligation, Payment, Student } from "@/src/types/index";
import {
  buildStudentLedgerViewModel,
  type ObligationDisplayStatus,
} from "@/src/utils/feeLedgerViewModel";

export interface FeeBreakdownCardProps {
  student: Student;
  obligations: FeeObligation[];
  payments: Payment[];
}

const STATUS_BADGE_STYLES: Record<
  ObligationDisplayStatus,
  { backgroundColor: string; borderColor: string; color: string }
> = {
  cleared: {
    backgroundColor: COLORS.emeraldLight,
    borderColor: COLORS.emeraldBorder,
    color: COLORS.emeraldDeeper,
  },
  partial: {
    backgroundColor: COLORS.amberLight,
    borderColor: COLORS.amberBorder,
    color: COLORS.amberText,
  },
  due: {
    backgroundColor: COLORS.amberLight,
    borderColor: COLORS.amberBorder,
    color: COLORS.amberText,
  },
  cancelled: {
    backgroundColor: COLORS.surfaceMuted,
    borderColor: COLORS.border,
    color: COLORS.textSecondary,
  },
};

export function FeeBreakdownCard({
  student,
  obligations,
  payments,
}: FeeBreakdownCardProps) {
  const ledger = useMemo(
    () => buildStudentLedgerViewModel(student, obligations, payments),
    [student, obligations, payments],
  );

  return (
    <View style={styles.card}>
      {/* Header */}
      <View style={styles.headerRow}>
        <Text style={styles.title} numberOfLines={1}>
          Fee Breakdown — {student.name}
        </Text>
        <Text style={styles.subtitle}>Class {student.gradeName}</Text>
      </View>

      {/* Single-row 3-column KPI strip (compact on phone) */}
      <View style={styles.statsStrip}>
        <View
          accessible
          accessibilityLabel={`Total Assigned: ${ledger.summary.totalAssignedFormatted}`}
          style={[styles.statCell, styles.statCellDivider]}
        >
          <Text style={styles.statLabel} numberOfLines={1}>
            Total assigned
          </Text>
          <Text
            style={styles.statValue}
            numberOfLines={1}
            adjustsFontSizeToFit
          >
            {ledger.summary.totalAssignedFormatted}
          </Text>
        </View>

        <View
          accessible
          accessibilityLabel={`Total Paid: ${ledger.summary.totalPaidFormatted}`}
          style={[styles.statCell, styles.statCellDivider]}
        >
          <Text style={styles.statLabel} numberOfLines={1}>
            Total paid
          </Text>
          <Text
            style={[styles.statValue, styles.statValuePaid]}
            numberOfLines={1}
            adjustsFontSizeToFit
          >
            {ledger.summary.totalPaidFormatted}
          </Text>
        </View>

        <View
          accessible
          accessibilityLabel={`Net Balance: ${ledger.summary.netBalanceFormatted}`}
          style={styles.statCell}
        >
          <Text style={styles.statLabel} numberOfLines={1}>
            Net balance
          </Text>
          <Text
            style={[
              styles.statValue,
              ledger.summary.netBalance === 0
                ? styles.statValuePaid
                : styles.statValueDue,
            ]}
            numberOfLines={1}
            adjustsFontSizeToFit
          >
            {ledger.summary.netBalanceFormatted}
          </Text>
        </View>
      </View>

      {ledger.settlementBanner ? (
        <View style={styles.bannerWrap}>
          <StatusBanner
            message={ledger.settlementBanner.message}
            variant={ledger.settlementBanner.variant}
          />
        </View>
      ) : null}

      {ledger.rows.length === 0 ? (
        <View style={styles.emptyBox}>
          <Text accessibilityRole="header" style={styles.emptyTitle}>
            No Fee Obligations Yet
          </Text>
          <Text style={styles.emptyText}>
            No fee obligations assigned by your school yet. Pull down to refresh
            or check back later.
          </Text>
        </View>
      ) : (
        <View style={styles.rowsContainer}>
          {ledger.rows.map((row, index) => {
            const badgePalette = STATUS_BADGE_STYLES[row.status];
            return (
              <View
                key={row.id}
                accessible
                accessibilityLabel={`${row.title}, ${row.feeTypeLabel}, ${row.feeAmountFormatted}, ${row.statusLabel}${row.detailLine ? `, ${row.detailLine}` : ""}`}
                style={[styles.monthRow, index > 0 && styles.monthRowDivider]}
              >
                <View style={styles.monthMeta}>
                  <Text style={styles.monthTitle} numberOfLines={1}>
                    {row.title}
                  </Text>
                  <Text style={styles.feeTypeText} numberOfLines={1}>
                    {row.feeTypeLabel}
                  </Text>
                  {row.detailLine ? (
                    <Text style={styles.partialSubText}>{row.detailLine}</Text>
                  ) : null}
                </View>

                <View style={styles.monthFinance}>
                  <Text style={styles.monthAmount}>
                    {row.feeAmountFormatted}
                  </Text>
                  <View
                    style={[
                      styles.statusPill,
                      {
                        backgroundColor: badgePalette.backgroundColor,
                        borderColor: badgePalette.borderColor,
                      },
                    ]}
                  >
                    <Text
                      style={[
                        styles.statusPillText,
                        { color: badgePalette.color },
                      ]}
                    >
                      {row.statusLabel}
                    </Text>
                  </View>
                </View>
              </View>
            );
          })}
        </View>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  card: {
    backgroundColor: COLORS.cardBg,
    borderColor: COLORS.border,
    borderWidth: 1,
    borderRadius: RADII.md,
    overflow: "hidden",
  },
  headerRow: {
    paddingHorizontal: SPACING.lg,
    paddingVertical: SPACING.md,
    borderBottomWidth: 1,
    borderBottomColor: COLORS.divider,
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
  statsStrip: {
    flexDirection: "row",
    borderBottomWidth: 1,
    borderBottomColor: COLORS.divider,
  },
  statCell: {
    flex: 1,
    minWidth: 0,
    paddingHorizontal: SPACING.md,
    paddingVertical: 10,
    gap: 2,
  },
  statCellDivider: {
    borderRightWidth: 1,
    borderRightColor: COLORS.divider,
  },
  statLabel: {
    fontSize: 11,
    fontWeight: "500",
    color: COLORS.textSecondary,
  },
  statValue: {
    fontSize: 16,
    fontWeight: "600",
    color: COLORS.textPrimary,
    letterSpacing: -0.3,
    fontVariant: ["tabular-nums"],
  },
  statValuePaid: {
    color: COLORS.emeraldPrimary,
  },
  statValueDue: {
    color: COLORS.amberText,
  },
  bannerWrap: {
    paddingHorizontal: SPACING.lg,
    paddingVertical: SPACING.sm,
    borderBottomWidth: 1,
    borderBottomColor: COLORS.divider,
  },
  emptyBox: {
    paddingHorizontal: SPACING.lg,
    paddingVertical: SPACING.xl,
    alignItems: "center",
    gap: SPACING.xs,
  },
  emptyTitle: {
    fontSize: 14,
    fontWeight: "600",
    color: COLORS.textPrimary,
  },
  emptyText: {
    fontSize: 13,
    color: COLORS.textMuted,
    textAlign: "center",
    lineHeight: 19,
  },
  rowsContainer: {
    backgroundColor: COLORS.cardBg,
  },
  monthRow: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    gap: SPACING.sm,
    paddingHorizontal: SPACING.lg,
    paddingVertical: 10,
  },
  monthRowDivider: {
    borderTopWidth: 1,
    borderTopColor: COLORS.divider,
  },
  monthMeta: {
    flex: 1,
    minWidth: 0,
    gap: 2,
  },
  monthTitle: {
    fontSize: 14,
    fontWeight: "500",
    color: COLORS.textPrimary,
  },
  feeTypeText: {
    fontSize: 12,
    color: COLORS.textMuted,
  },
  partialSubText: {
    fontSize: 11,
    fontWeight: "500",
    color: COLORS.amberText,
    marginTop: 1,
  },
  monthFinance: {
    flexDirection: "row",
    alignItems: "center",
    flexShrink: 0,
    gap: SPACING.sm,
  },
  monthAmount: {
    fontSize: 14,
    fontWeight: "600",
    color: COLORS.textPrimary,
    fontVariant: ["tabular-nums"],
  },
  statusPill: {
    borderWidth: 1,
    borderRadius: RADII.pill,
    paddingHorizontal: SPACING.sm,
    paddingVertical: 2,
  },
  statusPillText: {
    fontSize: 11,
    fontWeight: "500",
  },
});
