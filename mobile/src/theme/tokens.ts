export const COLORS = {
  // Neutral FeeEase-Kindstep surfaces & hairlines
  bg: "#f9f9f9",
  cardBg: "#ffffff",
  surfaceMuted: "#fafafa",
  border: "#e6e8ea",
  divider: "#f0f0f0",
  inputBg: "#ffffff",
  inputBorder: "#e6e8ea",

  // Primary brand green & success state (token names kept for compatibility)
  emeraldPrimary: "#167e4b",
  emeraldDark: "#12693e",
  emeraldDeeper: "#167e4b",
  emeraldLight: "#f0faf4",
  emeraldBorder: "#cfe9da",

  // Amber / pending state
  amberPrimary: "#b45309",
  amberText: "#b45309",
  amberLight: "#fffbeb",
  amberBorder: "#fde68a",

  // Danger / failed state
  dangerText: "#b91c1c",
  dangerBg: "#fbf2f0",
  dangerBorder: "#fbe3e3",

  // Neutral inks (WCAG AA >= 4.5:1 on white)
  textPrimary: "#161618",
  textLabel: "#525252",
  textSecondary: "#6b6b70",
  textMuted: "#707070",
  white: "#ffffff",
} as const;

export const RADII = {
  sm: 8,
  md: 12,
  lg: 16,
  pill: 9999,
} as const;

export const SPACING = {
  xs: 4,
  sm: 8,
  md: 12,
  lg: 16,
  xl: 24,
} as const;
