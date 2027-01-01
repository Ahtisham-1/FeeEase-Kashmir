import { useEffect, useRef, useState } from "react";
import {
  ActivityIndicator,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { useAuth } from "@/src/context/AuthContext";
import { COLORS, RADII, SPACING } from "@/src/theme/tokens";
import { StatusBanner } from "./StatusBanner";

export function AdminNoticeScreen() {
  const { userEmail, logout } = useAuth();
  const [isSigningOut, setIsSigningOut] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const signOutLockRef = useRef(false);
  const mountedRef = useRef(true);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);

  async function handleSignOut() {
    if (signOutLockRef.current || isSigningOut) return;
    signOutLockRef.current = true;
    setErrorMessage(null);
    setIsSigningOut(true);
    try {
      await logout();
    } catch {
      if (mountedRef.current) {
        setErrorMessage("Could not complete sign out. Please try again.");
      }
    } finally {
      signOutLockRef.current = false;
      if (mountedRef.current) {
        setIsSigningOut(false);
      }
    }
  }

  return (
    <SafeAreaView style={styles.safeArea}>
      <ScrollView contentContainerStyle={styles.container}>
        <View style={styles.card}>
          <View style={styles.cardHeader}>
            <Text accessibilityRole="header" style={styles.title}>
              Use the Desktop Web Portal
            </Text>
            {userEmail ? <Text style={styles.email}>{userEmail}</Text> : null}
          </View>
          <View style={styles.cardBody}>
            <Text style={styles.body}>
              This mobile app is for Parents only. Please use the FeeEase web
              portal on a desktop browser for Admin tasks.
            </Text>

            {errorMessage ? (
              <StatusBanner message={errorMessage} variant="error" />
            ) : null}

            <Pressable
              accessibilityRole="button"
              accessibilityLabel="Sign out"
              accessibilityState={{ busy: isSigningOut, disabled: isSigningOut }}
              disabled={isSigningOut}
              onPress={() => {
                void handleSignOut();
              }}
              style={({ pressed }) => [
                styles.button,
                pressed && styles.buttonPressed,
                isSigningOut && styles.buttonDisabled,
              ]}
            >
              {isSigningOut ? (
                <ActivityIndicator color={COLORS.white} />
              ) : (
                <Text style={styles.buttonText}>Sign Out</Text>
              )}
            </Pressable>
          </View>
        </View>
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safeArea: {
    flex: 1,
    backgroundColor: COLORS.bg,
  },
  container: {
    flexGrow: 1,
    justifyContent: "center",
    padding: SPACING.xl,
  },
  card: {
    backgroundColor: COLORS.cardBg,
    borderColor: COLORS.border,
    borderWidth: 1,
    borderRadius: RADII.md,
    overflow: "hidden",
  },
  cardHeader: {
    paddingHorizontal: SPACING.xl,
    paddingVertical: 18,
    borderBottomWidth: 1,
    borderBottomColor: COLORS.divider,
  },
  cardBody: {
    paddingHorizontal: SPACING.xl,
    paddingVertical: 20,
    gap: SPACING.lg,
  },
  title: {
    fontSize: 18,
    fontWeight: "600",
    color: COLORS.textPrimary,
    letterSpacing: -0.3,
  },
  email: {
    marginTop: 4,
    fontSize: 13,
    fontWeight: "500",
    color: COLORS.textMuted,
  },
  body: {
    fontSize: 14,
    lineHeight: 20,
    color: COLORS.textSecondary,
  },
  button: {
    width: "100%",
    minHeight: 42,
    borderRadius: RADII.sm,
    backgroundColor: COLORS.emeraldPrimary,
    alignItems: "center",
    justifyContent: "center",
  },
  buttonPressed: {
    backgroundColor: COLORS.emeraldDark,
  },
  buttonDisabled: {
    opacity: 0.55,
  },
  buttonText: {
    color: COLORS.white,
    fontSize: 14,
    fontWeight: "600",
  },
});
