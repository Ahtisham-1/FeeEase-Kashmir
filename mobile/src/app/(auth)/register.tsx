import { router } from "expo-router";
import { type ComponentRef, useEffect, useRef, useState } from "react";
import {
  ActivityIndicator,
  KeyboardAvoidingView,
  Platform,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { SymbolView } from "expo-symbols";
import { StatusBanner } from "@/src/components/common/StatusBanner";
import { ApiError } from "@/src/services/apiClient";
import { registerApi } from "@/src/services/authApi";
import { COLORS, RADII, SPACING } from "@/src/theme/tokens";
import {
  clearPendingRegistration,
  setPendingRegistration,
} from "@/src/utils/pendingRegistration";

export default function RegisterScreen() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const submitLockRef = useRef(false);
  const mountedRef = useRef(true);
  const passwordInputRef = useRef<ComponentRef<typeof TextInput>>(null);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);

  async function handleRegister() {
    if (submitLockRef.current || isSubmitting) return;
    setErrorMessage(null);

    const normalizedEmail = email.trim().toLowerCase();
    if (!normalizedEmail || !password) {
      setErrorMessage("Please enter an email address and password.");
      return;
    }

    submitLockRef.current = true;
    setIsSubmitting(true);
    try {
      await registerApi(normalizedEmail, password);
      // Keep password strictly in RAM (never in URL params) for post-OTP auto-login.
      setPendingRegistration(normalizedEmail, password);
      if (!mountedRef.current) return;
      router.push({
        pathname: "/(auth)/verify-otp",
        params: { email: normalizedEmail },
      });
    } catch (error) {
      clearPendingRegistration();
      if (!mountedRef.current) return;
      if (error instanceof ApiError) {
        setErrorMessage(error.message);
      } else {
        setErrorMessage(
          "Could not start registration. Please try again later.",
        );
      }
    } finally {
      submitLockRef.current = false;
      if (mountedRef.current) {
        setIsSubmitting(false);
      }
    }
  }

  return (
    <SafeAreaView style={styles.safeArea}>
      <KeyboardAvoidingView
        style={styles.flex}
        behavior={Platform.OS === "ios" ? "padding" : "height"}
      >
        <ScrollView
          contentContainerStyle={styles.scrollContent}
          keyboardShouldPersistTaps="handled"
        >
          <View style={styles.brandRow}>
            <View style={styles.brandMark}>
              <SymbolView
                name={{
                  ios: "building.2.fill",
                  android: "school",
                  web: "school",
                }}
                tintColor={COLORS.white}
                size={20}
              />
            </View>
            <Text style={styles.brandText}>FeeEase</Text>
          </View>

          <View style={styles.card}>
            <View style={styles.cardHeader}>
              <Text accessibilityRole="header" style={styles.title}>
                Create Account
              </Text>
              <Text style={styles.subtitle}>
                We will email a 6-digit verification code to confirm your account.
              </Text>
            </View>

            <View style={styles.cardBody}>
              {errorMessage ? (
                <StatusBanner message={errorMessage} variant="error" />
              ) : null}

              <View style={styles.fieldGroup}>
                <Text style={styles.label}>Email address</Text>
                <TextInput
                  style={styles.input}
                  accessibilityLabel="Email address"
                  value={email}
                  onChangeText={setEmail}
                  placeholder="you@example.com"
                  placeholderTextColor={COLORS.textMuted}
                  keyboardType="email-address"
                  autoCapitalize="none"
                  autoCorrect={false}
                  autoComplete="email"
                  textContentType="emailAddress"
                  editable={!isSubmitting}
                  returnKeyType="next"
                  onSubmitEditing={() => passwordInputRef.current?.focus()}
                />
              </View>

              <View style={styles.fieldGroup}>
                <Text style={styles.label}>Password</Text>
                <View style={styles.passwordRow}>
                  <TextInput
                    ref={passwordInputRef}
                    style={styles.passwordInput}
                    accessibilityLabel="Password"
                    value={password}
                    onChangeText={setPassword}
                    placeholder="Create a password"
                    placeholderTextColor={COLORS.textMuted}
                    secureTextEntry={!showPassword}
                    autoCapitalize="none"
                    autoCorrect={false}
                    textContentType="newPassword"
                    editable={!isSubmitting}
                    returnKeyType="done"
                    onSubmitEditing={() => {
                      void handleRegister();
                    }}
                  />
                  <Pressable
                    accessibilityRole="button"
                    accessibilityLabel={
                      showPassword ? "Hide password" : "Show password"
                    }
                    hitSlop={8}
                    onPress={() => setShowPassword((prev) => !prev)}
                    style={styles.toggleBtn}
                  >
                    <Text style={styles.toggleText}>
                      {showPassword ? "Hide" : "Show"}
                    </Text>
                  </Pressable>
                </View>
                <Text style={styles.helperText}>
                  Use at least 8 characters with letters and numbers.
                </Text>
              </View>

              <Pressable
                accessibilityRole="button"
                accessibilityLabel="Register and send verification code"
                accessibilityState={{ busy: isSubmitting, disabled: isSubmitting }}
                disabled={isSubmitting}
                onPress={() => {
                  void handleRegister();
                }}
                style={({ pressed }) => [
                  styles.primaryButton,
                  pressed && styles.primaryButtonPressed,
                  isSubmitting && styles.buttonDisabled,
                ]}
              >
                {isSubmitting ? (
                  <ActivityIndicator color={COLORS.white} />
                ) : (
                  <Text style={styles.primaryButtonText}>
                    Register & Send Verification Code
                  </Text>
                )}
              </Pressable>
            </View>

            <View style={styles.cardFooter}>
              <Pressable
                accessibilityRole="button"
                accessibilityLabel="Back to sign in"
                hitSlop={8}
                disabled={isSubmitting}
                onPress={() => {
                  clearPendingRegistration();
                  router.replace("/(auth)/login");
                }}
                style={styles.switchLink}
              >
                <Text style={styles.switchLinkText}>
                  Already have an account?{" "}
                  <Text style={styles.switchLinkAccent}>Log in</Text>
                </Text>
              </Pressable>
            </View>
          </View>
        </ScrollView>
      </KeyboardAvoidingView>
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
  scrollContent: {
    flexGrow: 1,
    justifyContent: "center",
    paddingHorizontal: SPACING.lg,
    paddingVertical: SPACING.xl,
  },
  brandRow: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    gap: 10,
    marginBottom: SPACING.xl,
  },
  brandMark: {
    width: 36,
    height: 36,
    borderRadius: 10,
    backgroundColor: COLORS.emeraldPrimary,
    alignItems: "center",
    justifyContent: "center",
  },
  brandText: {
    fontSize: 21,
    fontWeight: "600",
    color: COLORS.textPrimary,
    letterSpacing: -0.4,
  },
  card: {
    width: "100%",
    maxWidth: 420,
    alignSelf: "center",
    backgroundColor: COLORS.cardBg,
    borderColor: COLORS.border,
    borderWidth: 1,
    borderRadius: RADII.lg,
    overflow: "hidden",
  },
  cardHeader: {
    paddingHorizontal: SPACING.xl,
    paddingVertical: 20,
    borderBottomWidth: 1,
    borderBottomColor: COLORS.divider,
  },
  cardBody: {
    paddingHorizontal: SPACING.xl,
    paddingVertical: 20,
    gap: SPACING.lg,
  },
  cardFooter: {
    borderTopWidth: 1,
    borderTopColor: COLORS.divider,
    backgroundColor: COLORS.surfaceMuted,
    paddingHorizontal: SPACING.xl,
    paddingVertical: SPACING.md,
    alignItems: "center",
  },
  title: {
    fontSize: 20,
    fontWeight: "600",
    color: COLORS.textPrimary,
    letterSpacing: -0.4,
  },
  subtitle: {
    marginTop: 4,
    fontSize: 13,
    lineHeight: 18,
    color: COLORS.textMuted,
  },
  fieldGroup: {
    gap: 6,
  },
  label: {
    fontSize: 12,
    fontWeight: "500",
    color: COLORS.textLabel,
  },
  helperText: {
    fontSize: 12,
    color: COLORS.textMuted,
  },
  input: {
    minHeight: 42,
    backgroundColor: COLORS.inputBg,
    borderColor: COLORS.inputBorder,
    borderWidth: 1,
    borderRadius: RADII.sm,
    paddingHorizontal: SPACING.md,
    fontSize: 14,
    color: COLORS.textPrimary,
  },
  passwordRow: {
    flexDirection: "row",
    alignItems: "center",
    minHeight: 42,
    backgroundColor: COLORS.inputBg,
    borderColor: COLORS.inputBorder,
    borderWidth: 1,
    borderRadius: RADII.sm,
  },
  passwordInput: {
    flex: 1,
    minHeight: 42,
    paddingHorizontal: SPACING.md,
    fontSize: 14,
    color: COLORS.textPrimary,
  },
  toggleBtn: {
    minHeight: 40,
    paddingHorizontal: SPACING.md,
    justifyContent: "center",
  },
  toggleText: {
    fontSize: 12,
    fontWeight: "600",
    color: COLORS.emeraldPrimary,
  },
  primaryButton: {
    minHeight: 42,
    borderRadius: RADII.sm,
    backgroundColor: COLORS.emeraldPrimary,
    alignItems: "center",
    justifyContent: "center",
    marginTop: SPACING.xs,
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
  switchLink: {
    minHeight: 32,
    alignItems: "center",
    justifyContent: "center",
  },
  switchLinkText: {
    fontSize: 13,
    color: COLORS.textSecondary,
  },
  switchLinkAccent: {
    color: COLORS.emeraldPrimary,
    fontWeight: "600",
  },
});
