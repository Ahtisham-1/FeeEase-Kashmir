import { useEffect, useMemo, useState } from "react";
import {
  ActivityIndicator,
  Linking,
  Modal,
  Pressable,
  StyleSheet,
  Text,
  View,
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { WebView, type WebViewMessageEvent } from "react-native-webview";
import { COLORS, RADII, SPACING } from "@/src/theme/tokens";
import {
  buildRazorpayCheckoutHtml,
  isAllowedCheckoutNavigationUrl,
  isUpiIntentUrl,
  parseRazorpayMessage,
  type RazorpayCheckoutEvent,
} from "@/src/utils/razorpayCheckout";

export interface RazorpayCheckoutModalProps {
  visible: boolean;
  keyId: string;
  orderId: string;
  amountInr: number;
  currency?: string;
  studentName: string;
  feeLabel: string;
  prefillEmail?: string | null;
  onEvent: (event: RazorpayCheckoutEvent) => void;
  onClose: () => void;
}

export function RazorpayCheckoutModal({
  visible,
  keyId,
  orderId,
  amountInr,
  currency = "INR",
  studentName,
  feeLabel,
  prefillEmail,
  onEvent,
  onClose,
}: RazorpayCheckoutModalProps) {
  const [webError, setWebError] = useState<string | null>(null);
  const [reloadNonce, setReloadNonce] = useState(0);

  useEffect(() => {
    if (visible) {
      setWebError(null);
    }
  }, [visible, orderId]);

  const htmlResult = useMemo(() => {
    if (!visible) return { ok: true as const, html: "" };
    try {
      return {
        ok: true as const,
        html: buildRazorpayCheckoutHtml({
          keyId,
          orderId,
          amountInr,
          currency,
          name: "FeeEase",
          description: `${studentName} — ${feeLabel}`,
          prefillEmail,
        }),
      };
    } catch (error) {
      return {
        ok: false as const,
        message:
          error instanceof Error && error.message.trim()
            ? error.message
            : "Could not initialize secure checkout.",
      };
    }
  }, [visible, keyId, orderId, amountInr, currency, studentName, feeLabel, prefillEmail]);

  function handleMessage(event: WebViewMessageEvent) {
    const parsed = parseRazorpayMessage(event.nativeEvent.data);
    onEvent(parsed);
  }

  function handleRequest(request: { url: string }): boolean {
    const url = request.url ?? "";
    if (isUpiIntentUrl(url)) {
      void Linking.openURL(url).catch(() => {});
      return false;
    }
    return isAllowedCheckoutNavigationUrl(url);
  }

  return (
    <Modal
      visible={visible}
      animationType="slide"
      onRequestClose={onClose}
    >
      <SafeAreaView style={styles.safeArea}>
        <View style={styles.header}>
          <View style={styles.headerMeta}>
            <Text accessibilityRole="header" style={styles.headerTitle}>
              Secure Fee Payment
            </Text>
            <Text style={styles.headerSubtitle}>
              {studentName} • {feeLabel}
            </Text>
          </View>
          <Pressable
            accessibilityRole="button"
            accessibilityLabel="Close payment checkout"
            hitSlop={8}
            onPress={onClose}
            style={styles.closeButton}
          >
            <Text style={styles.closeText}>Close</Text>
          </Pressable>
        </View>

        {!htmlResult.ok || webError ? (
          <View style={styles.errorContainer}>
            <Text style={styles.errorTitle}>Checkout Unavailable</Text>
            <Text style={styles.errorMessage}>
              {!htmlResult.ok ? htmlResult.message : webError}
            </Text>
            <View style={styles.errorActions}>
              {htmlResult.ok ? (
                <Pressable
                  accessibilityRole="button"
                  accessibilityLabel="Retry loading checkout"
                  onPress={() => {
                    setWebError(null);
                    setReloadNonce((n) => n + 1);
                  }}
                  style={styles.retryButton}
                >
                  <Text style={styles.retryText}>Retry</Text>
                </Pressable>
              ) : null}
              <Pressable
                accessibilityRole="button"
                accessibilityLabel="Close checkout"
                onPress={onClose}
                style={styles.cancelButton}
              >
                <Text style={styles.cancelText}>Back to Pay Fees</Text>
              </Pressable>
            </View>
          </View>
        ) : (
          <WebView
            key={`${orderId}-${reloadNonce}`}
            source={{ html: htmlResult.html, baseUrl: "https://checkout.razorpay.com" }}
            originWhitelist={[
              "https://*",
              "about:blank",
              "upi:*",
              "tez:*",
              "phonepe:*",
              "paytmmp:*",
              "bhim:*",
            ]}
            onMessage={handleMessage}
            onShouldStartLoadWithRequest={handleRequest}
            onError={() =>
              setWebError(
                "Could not connect to Razorpay. Please check your internet and retry.",
              )
            }
            onHttpError={(event) => {
              if (event.nativeEvent.statusCode >= 500) {
                setWebError(
                  "Payment gateway is temporarily unavailable. Please try again shortly.",
                );
              }
            }}
            javaScriptEnabled
            domStorageEnabled
            mixedContentMode="never"
            allowsInlineMediaPlayback={false}
            startInLoadingState
            renderLoading={() => (
              <View style={styles.loadingOverlay}>
                <ActivityIndicator size="large" color={COLORS.emeraldPrimary} />
                <Text style={styles.loadingText}>Loading Razorpay Checkout…</Text>
              </View>
            )}
          />
        )}
      </SafeAreaView>
    </Modal>
  );
}

const styles = StyleSheet.create({
  safeArea: {
    flex: 1,
    backgroundColor: COLORS.bg,
  },
  header: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    gap: SPACING.sm,
    paddingHorizontal: SPACING.lg,
    paddingVertical: SPACING.md,
    backgroundColor: COLORS.cardBg,
    borderBottomWidth: 1,
    borderBottomColor: COLORS.border,
  },
  headerMeta: {
    flex: 1,
    gap: 2,
  },
  headerTitle: {
    fontSize: 16,
    fontWeight: "800",
    color: COLORS.textPrimary,
  },
  headerSubtitle: {
    fontSize: 12,
    color: COLORS.textSecondary,
  },
  closeButton: {
    minHeight: 36,
    paddingHorizontal: SPACING.md,
    borderRadius: RADII.sm,
    borderWidth: 1,
    borderColor: COLORS.border,
    backgroundColor: COLORS.inputBg,
    alignItems: "center",
    justifyContent: "center",
  },
  closeText: {
    fontSize: 13,
    fontWeight: "700",
    color: COLORS.textPrimary,
  },
  loadingOverlay: {
    position: "absolute",
    inset: 0,
    backgroundColor: COLORS.bg,
    alignItems: "center",
    justifyContent: "center",
    gap: SPACING.md,
  },
  loadingText: {
    fontSize: 14,
    fontWeight: "600",
    color: COLORS.textSecondary,
  },
  errorContainer: {
    flex: 1,
    alignItems: "center",
    justifyContent: "center",
    padding: SPACING.xl,
    gap: SPACING.md,
  },
  errorTitle: {
    fontSize: 18,
    fontWeight: "800",
    color: COLORS.textPrimary,
  },
  errorMessage: {
    fontSize: 14,
    color: COLORS.textSecondary,
    textAlign: "center",
    lineHeight: 20,
  },
  errorActions: {
    flexDirection: "row",
    gap: SPACING.sm,
    marginTop: SPACING.xs,
  },
  retryButton: {
    minHeight: 44,
    paddingHorizontal: SPACING.lg,
    borderRadius: RADII.md,
    backgroundColor: COLORS.emeraldPrimary,
    alignItems: "center",
    justifyContent: "center",
  },
  retryText: {
    color: COLORS.white,
    fontSize: 14,
    fontWeight: "700",
  },
  cancelButton: {
    minHeight: 44,
    paddingHorizontal: SPACING.lg,
    borderRadius: RADII.md,
    borderWidth: 1,
    borderColor: COLORS.border,
    backgroundColor: COLORS.cardBg,
    alignItems: "center",
    justifyContent: "center",
  },
  cancelText: {
    color: COLORS.textPrimary,
    fontSize: 14,
    fontWeight: "700",
  },
});
