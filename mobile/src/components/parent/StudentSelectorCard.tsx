import { SymbolView } from "expo-symbols";
import { Pressable, StyleSheet, Text, View } from "react-native";
import { COLORS, RADII, SPACING } from "@/src/theme/tokens";
import type { Student } from "@/src/types/index";

export interface StudentSelectorCardProps {
  students: Student[];
  selectedStudentId: string;
  onSelectStudent: (studentId: string) => void;
  onConnectToSchool: () => void;
}

export function StudentSelectorCard({
  students,
  selectedStudentId,
  onSelectStudent,
  onConnectToSchool,
}: StudentSelectorCardProps) {
  if (students.length === 0) {
    return (
      <View style={styles.emptyCard}>
        <View style={styles.emptyIconCircle}>
          <SymbolView
            name={{
              ios: "building.2.fill",
              android: "school",
              web: "school",
            }}
            tintColor={COLORS.textLabel}
            size={20}
          />
        </View>
        <Text accessibilityRole="header" style={styles.emptyTitle}>
          No Children Linked to This Account
        </Text>
        <Text style={styles.emptySubtitle}>
          Please contact the school office to link your parent account to your
          enrolled children.
        </Text>
        <Pressable
          accessibilityRole="button"
          accessibilityLabel="Connect to your school"
          onPress={onConnectToSchool}
          style={({ pressed }) => [
            styles.primaryButton,
            pressed && styles.primaryButtonPressed,
          ]}
        >
          <Text style={styles.primaryButtonText}>Connect to Your School</Text>
        </Pressable>
      </View>
    );
  }

  const activeChild =
    students.find((s) => s.id === selectedStudentId) ?? students[0];

  return (
    <View style={styles.card}>
      <View style={styles.cardHeader}>
        <SymbolView
          name={{
            ios: "person.2.fill",
            android: "group",
            web: "group",
          }}
          tintColor={COLORS.textLabel}
          size={16}
        />
        <Text style={styles.cardTitle}>My Enrolled Children</Text>
      </View>

      <View style={styles.cardBody}>
        {students.length > 1 ? (
          <View style={styles.selectorSection}>
            <Text style={styles.selectorLabel}>
              Select Child to View & Pay Fees
            </Text>
            <View style={styles.pillsGrid}>
              {students.map((child) => {
                const isSelected = child.id === activeChild.id;
                return (
                  <Pressable
                    key={child.id}
                    accessibilityRole="button"
                    accessibilityLabel={`${child.name}, Class ${child.gradeName}`}
                    accessibilityState={{ selected: isSelected }}
                    onPress={() => onSelectStudent(child.id)}
                    style={({ pressed }) => [
                      styles.childPill,
                      isSelected && styles.childPillSelected,
                      pressed && !isSelected && styles.childPillPressed,
                    ]}
                  >
                    <Text
                      style={[
                        styles.pillName,
                        isSelected && styles.pillNameSelected,
                      ]}
                      numberOfLines={1}
                    >
                      {child.name}
                    </Text>
                    <Text
                      style={[
                        styles.pillGrade,
                        isSelected && styles.pillGradeSelected,
                      ]}
                    >
                      Class {child.gradeName}
                    </Text>
                  </Pressable>
                );
              })}
            </View>
          </View>
        ) : null}

        <View
          style={[
            styles.summaryRow,
            students.length > 1 && styles.summaryRowDivider,
          ]}
        >
          <View style={styles.summaryMeta}>
            <Text style={styles.metaLabel}>Student</Text>
            <Text style={styles.studentName} numberOfLines={1}>
              {activeChild.name}
            </Text>
          </View>
          <View style={styles.classColumn}>
            <Text style={styles.metaLabel}>Class</Text>
            <View style={styles.classPill}>
              <Text style={styles.classPillText}>
                Class {activeChild.gradeName}
              </Text>
            </View>
          </View>
        </View>
      </View>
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
  cardHeader: {
    flexDirection: "row",
    alignItems: "center",
    gap: SPACING.sm,
    paddingHorizontal: SPACING.lg,
    paddingVertical: 14,
    borderBottomWidth: 1,
    borderBottomColor: COLORS.divider,
  },
  cardTitle: {
    fontSize: 15,
    fontWeight: "600",
    color: COLORS.textPrimary,
    letterSpacing: -0.2,
  },
  cardBody: {
    paddingHorizontal: SPACING.lg,
    paddingVertical: SPACING.lg,
  },
  emptyCard: {
    backgroundColor: COLORS.cardBg,
    borderColor: COLORS.border,
    borderWidth: 1,
    borderRadius: RADII.md,
    paddingHorizontal: SPACING.xl,
    paddingVertical: 36,
    alignItems: "center",
    gap: SPACING.sm,
  },
  emptyIconCircle: {
    width: 44,
    height: 44,
    borderRadius: RADII.pill,
    borderWidth: 1,
    borderColor: COLORS.border,
    backgroundColor: COLORS.surfaceMuted,
    alignItems: "center",
    justifyContent: "center",
    marginBottom: SPACING.xs,
  },
  emptyTitle: {
    fontSize: 16,
    fontWeight: "600",
    color: COLORS.textPrimary,
    textAlign: "center",
    letterSpacing: -0.2,
  },
  emptySubtitle: {
    fontSize: 13,
    lineHeight: 19,
    color: COLORS.textMuted,
    textAlign: "center",
    maxWidth: 290,
  },
  primaryButton: {
    marginTop: SPACING.sm,
    minHeight: 40,
    paddingHorizontal: SPACING.lg,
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
    fontSize: 13.5,
    fontWeight: "500",
  },
  selectorSection: {
    gap: SPACING.sm,
    paddingBottom: SPACING.lg,
  },
  selectorLabel: {
    fontSize: 12,
    fontWeight: "500",
    color: COLORS.textLabel,
  },
  pillsGrid: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: SPACING.sm,
  },
  childPill: {
    flexBasis: 130,
    flexGrow: 1,
    backgroundColor: COLORS.cardBg,
    borderColor: COLORS.border,
    borderWidth: 1,
    borderRadius: RADII.sm,
    paddingHorizontal: SPACING.md,
    paddingVertical: 10,
    gap: 2,
  },
  childPillSelected: {
    backgroundColor: COLORS.emeraldLight,
    borderColor: COLORS.emeraldPrimary,
  },
  childPillPressed: {
    backgroundColor: COLORS.surfaceMuted,
  },
  pillName: {
    fontSize: 14,
    fontWeight: "500",
    color: COLORS.textPrimary,
  },
  pillNameSelected: {
    color: COLORS.emeraldPrimary,
    fontWeight: "600",
  },
  pillGrade: {
    fontSize: 12,
    color: COLORS.textMuted,
  },
  pillGradeSelected: {
    color: COLORS.emeraldPrimary,
  },
  summaryRow: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    gap: SPACING.md,
  },
  summaryRowDivider: {
    paddingTop: SPACING.lg,
    borderTopWidth: 1,
    borderTopColor: COLORS.divider,
  },
  summaryMeta: {
    flex: 1,
    minWidth: 0,
    gap: 2,
  },
  classColumn: {
    alignItems: "flex-end",
    gap: 4,
  },
  metaLabel: {
    fontSize: 12,
    fontWeight: "500",
    color: COLORS.textMuted,
  },
  studentName: {
    fontSize: 18,
    fontWeight: "600",
    color: COLORS.textPrimary,
    letterSpacing: -0.25,
  },
  classPill: {
    backgroundColor: COLORS.surfaceMuted,
    borderColor: COLORS.border,
    borderWidth: 1,
    borderRadius: RADII.pill,
    paddingHorizontal: 10,
    paddingVertical: 2,
  },
  classPillText: {
    fontSize: 12,
    fontWeight: "500",
    color: COLORS.textLabel,
  },
});
