import { router } from "expo-router";
import { useEffect, useMemo, useRef, useState } from "react";
import {
  ActivityIndicator,
  KeyboardAvoidingView,
  Modal,
  Platform,
  Pressable,
  RefreshControl,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { StatusBanner } from "@/src/components/common/StatusBanner";
import { RazorpayCheckoutModal } from "@/src/components/parent/RazorpayCheckoutModal";
import { useAuth } from "@/src/context/AuthContext";
import { useSchoolData } from "@/src/context/SchoolDataContext";
import { ApiError } from "@/src/services/apiClient";
import { COLORS, RADII, SPACING } from "@/src/theme/tokens";
import type { PaymentOrder } from "@/src/types/index";
import {
  calculateSequentialFeeKnockout,
  getStudentFinancialSummary,
} from "@/src/utils/feeCalculator";
import { resolveActiveStudent } from "@/src/utils/feeLedgerViewModel";
import { formatRupees } from "@/src/utils/format";
import { validatePaymentInput } from "@/src/utils/paymentHelpers";
import {
  resolveRazorpayKeyId,
  type RazorpayCheckoutEvent,
} from "@/src/utils/razorpayCheckout";

export default function PayFeesScreen() {
  const { userEmail } = useAuth();
  const {
    students,
    fees,
    payments,
    selectedStudentId,
    isLoading,
    isRefreshing,
    isProcessingPayment,
    error,
    refreshData,
    createOrderForFee,
    verifyOrderAndRefresh,
  } = useSchoolData();

  const [selectedFeeId, setSelectedFeeId] = useState("");
  const [amountInput, setAmountInput] = useState("");
  const [validationError, setValidationError] = useState<string | null>(null);
  const [submissionError, setSubmissionError] = useState<string | null>(null);
  const [noticeMessage, setNoticeMessage] = useState<string | null>(null);
  const [pendingStatusCheck, setPendingStatusCheck] = useState(false);
  const [isVerifying, setIsVerifying] = useState(false);
  const [lastPaidAmount, setLastPaidAmount] = useState<number | null>(null);
  const [pendingConfirm, setPendingConfirm] = useState<{
    feeId: number;
    feeLabel: string;
    amount: number;
  } | null>(null);
  const [activeOrder, setActiveOrder] = useState<{
    order: PaymentOrder;
    feeLabel: string;
  } | null>(null);

  const submitLockRef = useRef(false);
  const checkoutHandledRef = useRef(false);
  const mountedRef = useRef(true);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);

  const razorpayKeyState = useMemo(() => {
    try {
      return { ok: true as const, keyId: resolveRazorpayKeyId() };
    } catch (err) {
      return {
        ok: false as const,
        message:
          err instanceof Error
            ? err.message
            : "Online payments are not configured yet.",
      };
    }
  }, []);

  const activeStudent = resolveActiveStudent(students, selectedStudentId);
  const activeStudentId = activeStudent?.id ?? "";

  useEffect(() => {
    setSelectedFeeId("");
    setAmountInput("");
    setValidationError(null);
    setSubmissionError(null);
    setNoticeMessage(null);
    setPendingStatusCheck(false);
    setLastPaidAmount(null);
    setPendingConfirm(null);
    setActiveOrder(null);
  }, [activeStudentId]);

  const financialSummary = useMemo(() => {
    if (!activeStudent) {
      return { totalFees: 0, totalAssigned: 0, totalPaid: 0, netBalance: 0 };
    }
    return getStudentFinancialSummary(activeStudent.id, fees, payments);
  }, [activeStudent, fees, payments]);

  const pendingObligations = useMemo(() => {
    if (!activeStudent) return [];
    return calculateSequentialFeeKnockout(
      activeStudent.id,
      fees,
      payments,
    ).filter((item) => item.remainingDue > 0);
  }, [activeStudent, fees, payments]);

  const selectedObligation = useMemo(() => {
    if (pendingObligations.length === 0) return null;
    return (
      pendingObligations.find((item) => item.id === selectedFeeId) ??
      pendingObligations[0]
    );
  }, [pendingObligations, selectedFeeId]);

  const selectedRemainingDue = selectedObligation?.remainingDue ?? 0;
  const selectedFeeLabel = selectedObligation
    ? `${selectedObligation.month} ${selectedObligation.academicYear}`
    : "";

  const netBalance = financialSummary.netBalance;

  useEffect(() => {
    if (
      !isProcessingPayment &&
      !submitLockRef.current &&
      pendingConfirm &&
      pendingConfirm.amount >
        (pendingObligations.find((o) => String(o.id) === String(pendingConfirm.feeId))
          ?.remainingDue ?? 0)
    ) {
      setPendingConfirm(null);
      setAmountInput("");
      setSubmissionError(null);
      setValidationError(
        "Your pending fee balance changed. Please review the updated balance before paying.",
      );
    }
  }, [isProcessingPayment, pendingConfirm, pendingObligations]);

  const parsedPreview = useMemo(
    () => validatePaymentInput(amountInput, selectedRemainingDue),
    [amountInput, selectedRemainingDue],
  );

  const isBusy = isProcessingPayment || isVerifying || submitLockRef.current;
  const formDisabled =
    isBusy || Boolean(error) || pendingStatusCheck || !razorpayKeyState.ok;
  const modalRemainingAfter = pendingConfirm
    ? Math.max(0, selectedRemainingDue - pendingConfirm.amount)
    : 0;
  const paymentBannerMessage =
    lastPaidAmount === null
      ? null
      : error
        ? `Payment of ${formatRupees(lastPaidAmount)} was verified, but your balance could not refresh. Tap Retry above before paying again.`
        : `Payment of ${formatRupees(lastPaidAmount)} verified! Ledger and receipts are updated.`;

  function handleSelectObligation(feeId: string) {
    if (isBusy || pendingStatusCheck) return;
    setSelectedFeeId(feeId);
    setAmountInput("");
    setValidationError(null);
    setSubmissionError(null);
    setNoticeMessage(null);
    setLastPaidAmount(null);
  }

  function handleInitiatePayment() {
    if (formDisabled || !selectedObligation) return;
    setValidationError(null);
    setSubmissionError(null);
    setNoticeMessage(null);
    setLastPaidAmount(null);

    const feeIdNum = Number(selectedObligation.id);
    if (!Number.isSafeInteger(feeIdNum) || feeIdNum <= 0) {
      setValidationError("Invalid fee obligation reference.");
      return;
    }

    const checked = validatePaymentInput(amountInput, selectedRemainingDue);
    if (!checked.valid) {
      setValidationError(checked.message);
      return;
    }

    setPendingConfirm({
      feeId: feeIdNum,
      feeLabel: selectedFeeLabel,
      amount: checked.amount,
    });
  }

  function handleCloseConfirmModal() {
    if (submitLockRef.current || isProcessingPayment) {
      return;
    }
    setPendingConfirm(null);
    setSubmissionError(null);
  }

  async function handleStartCheckout() {
    if (submitLockRef.current || isProcessingPayment || !pendingConfirm) return;
    if (!razorpayKeyState.ok) {
      setSubmissionError(razorpayKeyState.message);
      return;
    }

    submitLockRef.current = true;
    setSubmissionError(null);

    try {
      const order = await createOrderForFee(
        pendingConfirm.feeId,
        pendingConfirm.amount,
      );
      if (!mountedRef.current) return;

      if (!order.gatewayOrderId) {
        setSubmissionError(
          "Payment gateway order was not created. Please try again.",
        );
        return;
      }

      const feeLabel = pendingConfirm.feeLabel;
      checkoutHandledRef.current = false;
      setPendingConfirm(null);
      setActiveOrder({ order, feeLabel });
    } catch (err) {
      if (!mountedRef.current) return;
      setSubmissionError(
        err instanceof Error && err.message.trim()
          ? err.message
          : "Could not start payment checkout. Please try again.",
      );
    } finally {
      submitLockRef.current = false;
    }
  }

  async function handleCheckoutEvent(event: RazorpayCheckoutEvent) {
    const current = activeOrder;
    if (!current || checkoutHandledRef.current) return;
    checkoutHandledRef.current = true;

    if (event.type === "dismissed") {
      setActiveOrder(null);
      setNoticeMessage(
        "Payment window closed. If money was deducted, pull down to refresh before trying again.",
      );
      return;
    }

    if (event.type === "failed") {
      setActiveOrder(null);
      setValidationError(event.description);
      return;
    }

    if (event.type === "error") {
      setActiveOrder(null);
      setValidationError(event.message);
      return;
    }

    // Success returned by Razorpay WebView: backend verification is sole authority.
    setActiveOrder(null);
    if (
      current.order.gatewayOrderId &&
      event.razorpayOrderId !== current.order.gatewayOrderId
    ) {
      setValidationError(
        "Payment order mismatch detected. Please refresh your ledger before trying again.",
      );
      return;
    }

    submitLockRef.current = true;
    setIsVerifying(true);
    setValidationError(null);
    setNoticeMessage(null);
    setLastPaidAmount(null);

    try {
      const verified = await verifyOrderAndRefresh(current.order.id, {
        gateway_payment_id: event.razorpayPaymentId,
        ...(event.razorpaySignature
          ? { gateway_signature: event.razorpaySignature }
          : {}),
      });
      if (!mountedRef.current) return;

      setAmountInput("");
      setPendingStatusCheck(false);
      setLastPaidAmount(verified.amount);
    } catch (err) {
      if (!mountedRef.current) return;
      if (err instanceof ApiError && err.status === 401) {
        return;
      }
      // Calm recovery UX: never encourage a duplicate payment if verification timed out or dropped.
      if (
        err instanceof ApiError &&
        (err.code === "timeout" ||
          err.code === "network" ||
          err.status >= 500)
      ) {
        setPendingStatusCheck(true);
        setNoticeMessage(
          "Checking payment status… If money was deducted, wait a moment and tap Refresh Status. Do not pay again.",
        );
      } else {
        setValidationError(
          err instanceof Error && err.message.trim()
            ? err.message
            : "Could not verify your payment. Please refresh your ledger before trying again.",
        );
      }
    } finally {
      submitLockRef.current = false;
      if (mountedRef.current) {
        setIsVerifying(false);
      }
    }
  }

  async function handleRefreshStatus() {
    if (isRefreshing) return;
    const ok = await refreshData();
    if (ok && mountedRef.current) {
      setPendingStatusCheck(false);
      setNoticeMessage(
        "Ledger refreshed. Check History and Home before starting a new payment.",
      );
    }
  }

  if (isLoading) {
    return (
      <SafeAreaView edges={["left", "right", "bottom"]} style={styles.safeArea}>
        <View style={styles.centered}>
          <ActivityIndicator size="large" color={COLORS.emeraldPrimary} />
          <Text style={styles.loadingText}>Loading fee balance...</Text>
        </View>
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView edges={["left", "right", "bottom"]} style={styles.safeArea}>
      <KeyboardAvoidingView
        style={styles.flex}
        behavior={Platform.OS === "ios" ? "padding" : "height"}
      >
        <ScrollView
          contentContainerStyle={styles.scrollContent}
          keyboardShouldPersistTaps="handled"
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
                accessibilityLabel="Retry loading fee balance"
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
                  Submit Fee Payment
                </Text>
                <Text style={styles.subtitle}>
                  Connect to your school first to view and pay student fees.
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
            <>
              {netBalance === 0 || !selectedObligation ? (
                <View style={styles.card}>
                  <View style={styles.cardHeader}>
                    <Text accessibilityRole="header" style={styles.title}>
                      Submit Fee Payment
                    </Text>
                    <Text style={styles.subtitle}>
                      {activeStudent.name} · Class {activeStudent.gradeName} · Balance due: {formatRupees(0)}
                    </Text>
                  </View>
                  <View style={styles.cardBody}>
                    {paymentBannerMessage ? (
                      <StatusBanner
                        message={paymentBannerMessage}
                        variant={error ? "warning" : "success"}
                      />
                    ) : null}
                    <StatusBanner
                      message={`All fees for ${activeStudent.name} are fully settled!`}
                      variant="success"
                    />
                    {financialSummary.totalAssigned === 0 ? (
                      <Text style={styles.settledNote}>
                        No fee obligations have been assigned yet.
                      </Text>
                    ) : null}
                    <Pressable
                      accessibilityRole="button"
                      accessibilityLabel="View receipt history"
                      onPress={() => router.navigate("/(tabs)/history")}
                      style={({ pressed }) => [
                        styles.secondaryButton,
                        pressed && styles.secondaryButtonPressed,
                      ]}
                    >
                      <Text style={styles.secondaryButtonText}>
                        View Receipt History
                      </Text>
                    </Pressable>
                  </View>
                </View>
              ) : (
                <View style={styles.card}>
                  <View style={styles.cardHeader}>
                    <Text accessibilityRole="header" style={styles.title}>
                      Submit Fee Payment
                    </Text>
                    <Text style={styles.subtitle}>
                      {activeStudent.name} · Class {activeStudent.gradeName} · Balance due: {formatRupees(netBalance)}
                    </Text>
                  </View>

                  <View style={styles.cardBody}>
                    {!razorpayKeyState.ok ? (
                    <StatusBanner
                      message={razorpayKeyState.message}
                      variant="warning"
                    />
                  ) : null}

                  {isVerifying ? (
                    <View style={styles.verifyingBox}>
                      <ActivityIndicator
                        size="small"
                        color={COLORS.emeraldPrimary}
                      />
                      <Text style={styles.verifyingText}>
                        Verifying your payment… Do not close or pay again.
                      </Text>
                    </View>
                  ) : null}

                  {paymentBannerMessage ? (
                    <StatusBanner
                      message={paymentBannerMessage}
                      variant={error ? "warning" : "success"}
                    />
                  ) : null}

                  {noticeMessage ? (
                    <StatusBanner message={noticeMessage} variant="warning" />
                  ) : null}

                  {pendingStatusCheck ? (
                    <Pressable
                      accessibilityRole="button"
                      accessibilityLabel="Refresh payment status"
                      accessibilityState={{
                        busy: isRefreshing,
                        disabled: isRefreshing,
                      }}
                      disabled={isRefreshing}
                      onPress={() => {
                        void handleRefreshStatus();
                      }}
                      style={({ pressed }) => [
                        styles.secondaryButton,
                        pressed && styles.secondaryButtonPressed,
                        isRefreshing && styles.buttonDisabled,
                      ]}
                    >
                      <Text style={styles.secondaryButtonText}>
                        {isRefreshing ? "Checking status..." : "Refresh Status"}
                      </Text>
                    </Pressable>
                  ) : null}

                  {validationError ? (
                    <StatusBanner message={validationError} variant="error" />
                  ) : null}

                  <View style={styles.fieldGroup}>
                    <Text style={styles.label}>Select Pending Month</Text>
                    <View style={styles.monthPillsGrid}>
                      {pendingObligations.map((item) => {
                        const isSelected = item.id === selectedObligation.id;
                        return (
                          <Pressable
                            key={item.id}
                            accessibilityRole="button"
                            accessibilityLabel={`${item.month} ${item.academicYear}, due ${formatRupees(item.remainingDue)}`}
                            accessibilityState={{
                              selected: isSelected,
                              disabled: isBusy || pendingStatusCheck,
                            }}
                            disabled={isBusy || pendingStatusCheck}
                            onPress={() => handleSelectObligation(item.id)}
                            style={[
                              styles.monthPill,
                              isSelected && styles.monthPillSelected,
                            ]}
                          >
                            <Text
                              style={[
                                styles.monthPillTitle,
                                isSelected && styles.monthPillTextSelected,
                              ]}
                            >
                              {item.month} {item.academicYear}
                            </Text>
                            <Text
                              style={[
                                styles.monthPillDue,
                                isSelected && styles.monthPillTextSelected,
                              ]}
                            >
                              Due {formatRupees(item.remainingDue)}
                            </Text>
                          </Pressable>
                        );
                      })}
                    </View>
                  </View>

                  <View style={styles.fieldGroup}>
                    <View style={styles.labelRow}>
                      <Text style={styles.label}>Payment Amount (₹)</Text>
                      <Pressable
                        accessibilityRole="button"
                        hitSlop={8}
                        disabled={formDisabled}
                        onPress={() => {
                          setAmountInput(String(selectedRemainingDue));
                          setValidationError(null);
                          setNoticeMessage(null);
                          setLastPaidAmount(null);
                        }}
                        style={styles.quickFillBtn}
                      >
                        <Text style={styles.quickFillText}>
                          Pay Full ({formatRupees(selectedRemainingDue)})
                        </Text>
                      </Pressable>
                    </View>

                    <View style={styles.amountInputRow}>
                      <Text style={styles.currencyPrefix}>₹</Text>
                      <TextInput
                        style={styles.amountInput}
                        accessibilityLabel="Payment amount in rupees"
                        value={amountInput}
                        onChangeText={(text) => {
                          setAmountInput(text.replace(/[^\d.,]/g, ""));
                          if (validationError) setValidationError(null);
                          if (noticeMessage) setNoticeMessage(null);
                          if (lastPaidAmount !== null) setLastPaidAmount(null);
                        }}
                        placeholder="Enter whole rupee amount"
                        placeholderTextColor={COLORS.textMuted}
                        keyboardType="numeric"
                        editable={!formDisabled}
                        returnKeyType="done"
                        onSubmitEditing={handleInitiatePayment}
                      />
                    </View>
                  </View>

                  {parsedPreview.valid ? (
                    <View style={styles.previewBox}>
                      <Text style={styles.previewLabel}>
                        Remaining for {selectedFeeLabel}:
                      </Text>
                      <Text
                        style={[
                          styles.previewValue,
                          selectedRemainingDue - parsedPreview.amount === 0
                            ? styles.previewCleared
                            : styles.previewPending,
                        ]}
                      >
                        {formatRupees(
                          selectedRemainingDue - parsedPreview.amount,
                        )}
                        {selectedRemainingDue - parsedPreview.amount === 0
                          ? " (Cleared)"
                          : ""}
                      </Text>
                    </View>
                  ) : null}

                  <Pressable
                    accessibilityRole="button"
                    accessibilityLabel={
                      parsedPreview.valid
                        ? `Proceed to pay ${formatRupees(parsedPreview.amount)} for ${selectedFeeLabel}`
                        : "Proceed to pay"
                    }
                    accessibilityState={{
                      disabled: formDisabled || !amountInput.trim(),
                    }}
                    disabled={formDisabled || !amountInput.trim()}
                    onPress={handleInitiatePayment}
                    style={({ pressed }) => [
                      styles.primaryButton,
                      pressed && styles.primaryButtonPressed,
                      (formDisabled || !amountInput.trim()) &&
                        styles.buttonDisabled,
                    ]}
                  >
                    <Text style={styles.primaryButtonText}>
                      {parsedPreview.valid
                        ? `Proceed to Pay ${formatRupees(parsedPreview.amount)}`
                        : "Proceed to Pay"}
                    </Text>
                  </Pressable>
                  </View>
                </View>
              )}
            </>
          ) : null}
        </ScrollView>
      </KeyboardAvoidingView>

      <Modal
        visible={pendingConfirm !== null}
        transparent
        animationType="fade"
        onRequestClose={handleCloseConfirmModal}
      >
        <View style={styles.modalBackdrop}>
          <View style={styles.modalCard}>
            <ScrollView
              bounces={false}
              contentContainerStyle={styles.modalScrollContent}
            >
              <Text accessibilityRole="header" style={styles.modalTitle}>
                Confirm Fee Payment
              </Text>
              <Text style={styles.modalSubtitle}>
                You will complete this payment securely via Razorpay:
              </Text>

              {activeStudent && pendingConfirm ? (
                <View style={styles.confirmBox}>
                  <Text style={styles.confirmStudent}>
                    {activeStudent.name} • Class {activeStudent.gradeName}
                  </Text>
                  <Text style={styles.confirmMonth}>
                    {pendingConfirm.feeLabel}
                  </Text>
                  <Text style={styles.confirmAmount}>
                    {formatRupees(pendingConfirm.amount)}
                  </Text>
                  <Text style={styles.confirmRemaining}>
                    {modalRemainingAfter === 0
                      ? `Fully clears ${pendingConfirm.feeLabel}!`
                      : `Remaining for ${pendingConfirm.feeLabel}: ${formatRupees(modalRemainingAfter)}`}
                  </Text>
                </View>
              ) : null}

              {submissionError ? (
                <StatusBanner message={submissionError} variant="error" />
              ) : null}

              <View style={styles.modalActions}>
                <Pressable
                  accessibilityRole="button"
                  accessibilityLabel="Cancel fee payment"
                  accessibilityState={{ disabled: isProcessingPayment }}
                  disabled={isProcessingPayment}
                  onPress={handleCloseConfirmModal}
                  style={[
                    styles.modalCancelBtn,
                    isProcessingPayment && styles.buttonDisabled,
                  ]}
                >
                  <Text style={styles.modalCancelText}>Cancel</Text>
                </Pressable>

                <Pressable
                  accessibilityRole="button"
                  accessibilityLabel={
                    pendingConfirm
                      ? `Confirm and pay ${formatRupees(pendingConfirm.amount)}`
                      : "Confirm and pay"
                  }
                  accessibilityState={{
                    busy: isProcessingPayment,
                    disabled: isProcessingPayment,
                  }}
                  disabled={isProcessingPayment}
                  onPress={() => {
                    void handleStartCheckout();
                  }}
                  style={({ pressed }) => [
                    styles.modalConfirmBtn,
                    pressed && styles.primaryButtonPressed,
                    isProcessingPayment && styles.buttonDisabled,
                  ]}
                >
                  {isProcessingPayment ? (
                    <View style={styles.processingRow}>
                      <ActivityIndicator size="small" color={COLORS.white} />
                      <Text style={styles.modalConfirmText}>Creating…</Text>
                    </View>
                  ) : (
                    <Text style={styles.modalConfirmText}>Proceed & Pay</Text>
                  )}
                </Pressable>
              </View>
            </ScrollView>
          </View>
        </View>
      </Modal>

      <RazorpayCheckoutModal
        visible={activeOrder !== null && razorpayKeyState.ok}
        keyId={razorpayKeyState.ok ? razorpayKeyState.keyId : ""}
        orderId={activeOrder?.order.gatewayOrderId ?? ""}
        amountInr={activeOrder?.order.expectedAmount ?? 0}
        currency={activeOrder?.order.currency ?? "INR"}
        studentName={activeStudent?.name ?? "Student"}
        feeLabel={activeOrder?.feeLabel ?? "School Fee"}
        prefillEmail={userEmail}
        onEvent={(evt) => {
          void handleCheckoutEvent(evt);
        }}
        onClose={() => {
          void handleCheckoutEvent({ type: "dismissed" });
        }}
      />
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safeArea: {
    flex: 1,
    backgroundColor: COLORS.bg,
  },
  flex: {
    flex: 1,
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
    gap: SPACING.lg,
  },
  title: {
    fontSize: 16,
    fontWeight: "600",
    color: COLORS.textPrimary,
    letterSpacing: -0.2,
  },
  subtitle: {
    marginTop: 2,
    fontSize: 12.5,
    color: COLORS.textMuted,
    lineHeight: 18,
    fontVariant: ["tabular-nums"],
  },
  verifyingBox: {
    flexDirection: "row",
    alignItems: "center",
    gap: SPACING.sm,
    backgroundColor: COLORS.emeraldLight,
    borderColor: COLORS.emeraldBorder,
    borderWidth: 1,
    borderRadius: RADII.sm,
    padding: SPACING.md,
  },
  verifyingText: {
    flex: 1,
    fontSize: 13,
    fontWeight: "600",
    color: COLORS.emeraldDeeper,
  },
  fieldGroup: {
    gap: SPACING.xs + 2,
  },
  monthPillsGrid: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: SPACING.sm,
  },
  monthPill: {
    borderWidth: 1,
    borderColor: COLORS.border,
    backgroundColor: COLORS.cardBg,
    borderRadius: RADII.sm,
    paddingHorizontal: SPACING.md,
    paddingVertical: 8,
    minWidth: 120,
  },
  monthPillSelected: {
    backgroundColor: COLORS.emeraldPrimary,
    borderColor: COLORS.emeraldPrimary,
  },
  monthPillTitle: {
    fontSize: 13,
    fontWeight: "600",
    color: COLORS.textPrimary,
  },
  monthPillDue: {
    fontSize: 11.5,
    fontWeight: "500",
    color: COLORS.textMuted,
    fontVariant: ["tabular-nums"],
  },
  monthPillTextSelected: {
    color: COLORS.white,
  },
  labelRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    alignItems: "center",
    justifyContent: "space-between",
    gap: SPACING.xs,
  },
  label: {
    fontSize: 12,
    fontWeight: "500",
    color: COLORS.textLabel,
  },
  quickFillBtn: {
    paddingVertical: 2,
    paddingHorizontal: 4,
  },
  quickFillText: {
    fontSize: 12,
    fontWeight: "600",
    color: COLORS.emeraldPrimary,
  },
  amountInputRow: {
    flexDirection: "row",
    alignItems: "center",
    minHeight: 42,
    backgroundColor: COLORS.inputBg,
    borderColor: COLORS.inputBorder,
    borderWidth: 1,
    borderRadius: RADII.sm,
    paddingHorizontal: SPACING.md,
    gap: 6,
  },
  currencyPrefix: {
    fontSize: 15,
    fontWeight: "500",
    color: COLORS.textMuted,
  },
  amountInput: {
    flex: 1,
    fontSize: 15,
    fontWeight: "500",
    color: COLORS.textPrimary,
    paddingVertical: 8,
    fontVariant: ["tabular-nums"],
  },
  previewBox: {
    flexDirection: "row",
    flexWrap: "wrap",
    alignItems: "center",
    justifyContent: "space-between",
    gap: SPACING.xs,
    backgroundColor: COLORS.emeraldLight,
    borderColor: COLORS.emeraldBorder,
    borderWidth: 1,
    borderRadius: RADII.sm,
    paddingHorizontal: SPACING.md,
    paddingVertical: SPACING.sm + 2,
  },
  previewLabel: {
    fontSize: 13,
    fontWeight: "600",
    color: COLORS.textSecondary,
  },
  previewValue: {
    fontSize: 14,
    fontWeight: "800",
  },
  previewCleared: {
    color: COLORS.emeraldDeeper,
  },
  previewPending: {
    color: COLORS.amberText,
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
    opacity: 0.5,
  },
  primaryButtonText: {
    color: COLORS.white,
    fontSize: 14,
    fontWeight: "600",
  },
  secondaryButton: {
    minHeight: 40,
    borderRadius: RADII.sm,
    borderWidth: 1,
    borderColor: COLORS.border,
    backgroundColor: COLORS.cardBg,
    alignItems: "center",
    justifyContent: "center",
  },
  secondaryButtonPressed: {
    backgroundColor: COLORS.surfaceMuted,
  },
  secondaryButtonText: {
    fontSize: 13,
    fontWeight: "500",
    color: COLORS.textPrimary,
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
  modalBackdrop: {
    flex: 1,
    backgroundColor: "rgba(0, 0, 0, 0.35)",
    justifyContent: "center",
    padding: SPACING.lg,
  },
  modalCard: {
    maxHeight: "90%",
    backgroundColor: COLORS.cardBg,
    borderColor: COLORS.border,
    borderWidth: 1,
    borderRadius: RADII.lg,
    overflow: "hidden",
  },
  modalScrollContent: {
    padding: SPACING.xl,
    gap: SPACING.md,
  },
  modalTitle: {
    fontSize: 16,
    fontWeight: "600",
    color: COLORS.textPrimary,
    letterSpacing: -0.2,
  },
  modalSubtitle: {
    fontSize: 12.5,
    color: COLORS.textMuted,
  },
  confirmBox: {
    backgroundColor: COLORS.surfaceMuted,
    borderColor: COLORS.border,
    borderWidth: 1,
    borderRadius: 10,
    padding: SPACING.lg,
    gap: 4,
  },
  confirmStudent: {
    fontSize: 13.5,
    fontWeight: "600",
    color: COLORS.textPrimary,
  },
  confirmMonth: {
    fontSize: 12,
    fontWeight: "500",
    color: COLORS.textMuted,
  },
  confirmAmount: {
    marginTop: 4,
    fontSize: 26,
    fontWeight: "600",
    color: COLORS.textPrimary,
    letterSpacing: -0.5,
    fontVariant: ["tabular-nums"],
  },
  confirmRemaining: {
    marginTop: 2,
    fontSize: 12,
    fontWeight: "500",
    color: COLORS.emeraldPrimary,
  },
  modalActions: {
    flexDirection: "row",
    gap: SPACING.sm,
    marginTop: SPACING.xs,
  },
  modalCancelBtn: {
    flex: 1,
    minHeight: 40,
    borderRadius: RADII.sm,
    borderWidth: 1,
    borderColor: COLORS.border,
    backgroundColor: COLORS.cardBg,
    alignItems: "center",
    justifyContent: "center",
  },
  modalCancelText: {
    fontSize: 13.5,
    fontWeight: "500",
    color: COLORS.textPrimary,
  },
  modalConfirmBtn: {
    flex: 1.3,
    minHeight: 40,
    borderRadius: RADII.sm,
    backgroundColor: COLORS.emeraldPrimary,
    alignItems: "center",
    justifyContent: "center",
    paddingHorizontal: SPACING.md,
  },
  processingRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: SPACING.sm,
  },
  modalConfirmText: {
    fontSize: 13.5,
    fontWeight: "600",
    color: COLORS.white,
  },
  settledNote: {
    fontSize: 13,
    color: COLORS.textSecondary,
    lineHeight: 18,
  },
});
