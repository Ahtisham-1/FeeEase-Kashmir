import React, { useEffect, useState } from 'react';
import { ApiError } from '../services/apiClient';
import { registerApi, verifyOtpApi } from '../services/authApi';
import { SchoolIcon } from '../components/common/Icons';

interface LoginPageProps {
  onLogin: (email: string, password: string) => Promise<void>;
  sessionMessage?: string | null;
}

function validateSignupPassword(value: string): string | null {
  if (value.length < 8) {
    return "Password must contain at least 8 characters";
  }
  if (!/\p{L}/u.test(value) || !/\d/.test(value)) {
    return "Password must include at least one letter and one number";
  }
  return null;
}

const inputClass =
  "h-10 w-full rounded-[8px] border border-[#e6e8ea] bg-white px-3 text-sm font-normal text-[#161618] placeholder:text-[#707070] shadow-[0_1px_2px_rgba(0,0,0,0.03)] outline-none transition-[border-color,box-shadow] duration-150 focus:border-[#161618] focus:ring-2 focus:ring-[#161618]/10 disabled:cursor-not-allowed disabled:bg-[#fafafa] disabled:text-[#707070]";

const labelClass = "text-xs font-medium text-[#525252]";

export function LoginPage({ onLogin, sessionMessage }: LoginPageProps) {
  const [isRegistering, setIsRegistering] = useState(false);
  const [isVerifyingOtp, setIsVerifyingOtp] = useState(false);

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [otpCode, setOtpCode] = useState("");
  const [otpEmail, setOtpEmail] = useState("");

  const [errorMsg, setErrorMsg] = useState("");
  const [successMsg, setSuccessMsg] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [cooldownSeconds, setCooldownSeconds] = useState(0);

  useEffect(() => {
    if (cooldownSeconds <= 0) return;

    const timer = window.setInterval(() => {
      setCooldownSeconds((seconds) => Math.max(0, seconds - 1));
    }, 1000);

    return () => window.clearInterval(timer);
  }, [cooldownSeconds]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg("");
    setSuccessMsg("");
    setIsLoading(true);

    const normalizedEmail = email.trim().toLowerCase();
    const trimmedOtp = otpCode.trim();

    try {
      if (isRegistering) {
        if (!isVerifyingOtp) {
          const passwordError = validateSignupPassword(password);
          if (passwordError) {
            setErrorMsg(passwordError);
            return;
          }
          if (cooldownSeconds > 0 && normalizedEmail === otpEmail) {
            setErrorMsg(
              `Please wait ${cooldownSeconds} seconds before requesting another OTP for this email.`,
            );
            return;
          }

          // STEP 1: Registration already creates the pending record and sends the OTP.
          await registerApi(normalizedEmail, password);
          setIsVerifyingOtp(true);
          setOtpEmail(normalizedEmail);
          setCooldownSeconds(60);
          setSuccessMsg(`Account created! A 6-digit verification code was sent to ${normalizedEmail}`);
        } else {
          // STEP 2: Verify OTP code + Auto-login
          await verifyOtpApi(normalizedEmail, trimmedOtp);
          setSuccessMsg("Email verified! Logging you in...");
          await onLogin(normalizedEmail, password);
        }
      } else {
        // Standard Login Mode
        await onLogin(normalizedEmail, password);
      }
    } catch (error) {
      if (error instanceof ApiError) {
        setErrorMsg(error.message);
      } else {
        setErrorMsg("Something went wrong");
      }
    } finally {
      setIsLoading(false);
    }
  };

  const handleResendOtp = async () => {
    if (cooldownSeconds > 0) return;

    setErrorMsg("");
    setIsLoading(true);
    const normalizedEmail = email.trim().toLowerCase();
    try {
      await registerApi(normalizedEmail, password);
      setOtpEmail(normalizedEmail);
      setCooldownSeconds(60);
      setSuccessMsg("A new verification code was sent to your email.");
    } catch (error) {
      setErrorMsg(error instanceof ApiError ? error.message : "Could not resend the verification code");
    } finally {
      setIsLoading(false);
    }
  };

  const title = !isRegistering
    ? "FeeEase Login"
    : !isVerifyingOtp
      ? "Create Account"
      : "Verify Your Email";

  const subtitle = !isRegistering
    ? "Sign in with your email and password to continue"
    : !isVerifyingOtp
      ? "Enter your details to receive a 6-digit verification code"
      : "Enter the 6-digit code sent to your email address";

  return (
    <div className="flex min-h-dvh flex-col items-center justify-center bg-[#f9f9f9] px-4 py-10 font-kindstep text-[#161618]">
      {/* Brand Mark */}
      <div className="mb-6 inline-flex items-center gap-2.5">
        <span className="grid size-9 shrink-0 place-items-center rounded-[10px] bg-[#167e4b] text-white shadow-[0_1px_2px_rgba(0,0,0,0.08)]">
          <SchoolIcon className="size-5" />
        </span>
        <span className="text-[21px] font-semibold leading-none tracking-[-0.02em] text-[#161618]">
          FeeEase
        </span>
      </div>

      {/* Main Card */}
      <div className="w-full max-w-[420px] overflow-hidden rounded-[16px] border border-[#e6e8ea] bg-white shadow-[0_1px_3px_rgba(0,0,0,0.04),0_8px_24px_-12px_rgba(0,0,0,0.06)]">
        <div className="border-b border-[#f0f0f0] px-6 py-5">
          <h1 className="text-[20px] font-semibold leading-tight tracking-[-0.02em] text-[#161618]">
            {title}
          </h1>
          <p className="mt-1 text-[13px] text-[#707070]">{subtitle}</p>
        </div>

        <form onSubmit={handleSubmit} className="flex flex-col gap-4 px-6 py-5">
          {/* Status banners */}
          {errorMsg && (
            <div
              className="rounded-[8px] border border-[#fbe3e3] bg-[#fbf2f0] px-3.5 py-2.5 text-xs font-medium leading-relaxed text-[#b91c1c]"
              role="alert"
            >
              {errorMsg}
            </div>
          )}

          {!errorMsg && !successMsg && sessionMessage && (
            <div
              className="rounded-[8px] border border-[#fde68a] bg-[#fffbeb] px-3.5 py-2.5 text-xs font-medium leading-relaxed text-[#b45309]"
              role="status"
            >
              {sessionMessage}
            </div>
          )}

          {successMsg && (
            <div
              className="rounded-[8px] border border-[#cfe9da] bg-[#f0faf4] px-3.5 py-2.5 text-xs font-medium leading-relaxed text-[#167e4b]"
              role="status"
            >
              {successMsg}
            </div>
          )}

          {/* Email input (locked when verifying OTP) */}
          <div className="flex flex-col gap-1.5">
            <label htmlFor="login-email" className={labelClass}>
              Email address
            </label>
            <input
              id="login-email"
              type="email"
              autoComplete="email"
              placeholder="you@example.com"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className={inputClass}
              required
              disabled={isVerifyingOtp}
            />
          </div>

          {/* Password input (hidden when verifying OTP) */}
          {!isVerifyingOtp && (
            <div className="flex flex-col gap-1.5">
              <label htmlFor="login-password" className={labelClass}>
                Password
              </label>
              <input
                id="login-password"
                type="password"
                autoComplete={isRegistering ? "new-password" : "current-password"}
                placeholder={isRegistering ? "Create a password" : "Enter your password"}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className={inputClass}
                minLength={isRegistering ? 8 : undefined}
                required
              />
              {isRegistering && (
                <p className="text-xs text-[#707070]">
                  Use at least 8 characters with letters and numbers.
                </p>
              )}
            </div>
          )}

          {/* 6-Digit OTP Code Input */}
          {isRegistering && isVerifyingOtp && (
            <div className="flex flex-col gap-1.5">
              <label htmlFor="login-otp" className={labelClass}>
                6-digit verification code
              </label>
              <input
                id="login-otp"
                type="text"
                inputMode="numeric"
                autoComplete="one-time-code"
                maxLength={6}
                value={otpCode}
                onChange={(e) => setOtpCode(e.target.value)}
                placeholder="123456"
                className={`${inputClass} h-12 pl-[0.35em] text-center font-mono text-[20px] font-semibold tracking-[0.35em] tabular-nums`}
                required
                autoFocus
              />
            </div>
          )}

          {/* Primary Action Button */}
          <button
            type="submit"
            disabled={isLoading}
            className="mt-1 inline-flex h-10 w-full cursor-pointer items-center justify-center gap-2 rounded-[8px] border border-[#167e4b] bg-[#167e4b] px-4 text-sm font-medium text-white shadow-[0_1px_2px_rgba(0,0,0,0.05)] transition-[background-color,box-shadow] duration-150 hover:border-[#12693e] hover:bg-[#12693e] hover:shadow-[0_6px_16px_-6px_rgba(22,126,75,0.45)] focus-visible:outline-[#167e4b] disabled:pointer-events-none disabled:opacity-50"
          >
            {isLoading ? "Please wait..." : (
              !isRegistering ? "Login" :
              !isVerifyingOtp ? "Register & Send Verification Code" : "Verify & Enter FeeEase"
            )}
          </button>

          {/* Resend and Edit Email controls during OTP verification */}
          {isRegistering && isVerifyingOtp && (
            <div className="flex flex-col gap-3 pt-1">
              <p
                className="text-center text-xs text-[#707070] tabular-nums"
                role="status"
                aria-live="polite"
              >
                {cooldownSeconds > 0
                  ? `You can request another OTP after ${cooldownSeconds} seconds.`
                  : "You can request another OTP now."}
              </p>
              <div className="grid grid-cols-2 gap-2">
                <button
                  type="button"
                  className="inline-flex h-9 cursor-pointer items-center justify-center rounded-[8px] border border-[#e6e8ea] bg-white px-3 text-[13px] font-medium text-[#161618] shadow-[0_1px_2px_rgba(0,0,0,0.05)] transition-colors hover:bg-[#fafafa] focus-visible:outline-[#161618] disabled:pointer-events-none disabled:opacity-45"
                  onClick={handleResendOtp}
                  disabled={isLoading || cooldownSeconds > 0}
                >
                  {cooldownSeconds > 0 ? `Resend in ${cooldownSeconds}s` : "Resend Code"}
                </button>
                <button
                  type="button"
                  className="inline-flex h-9 cursor-pointer items-center justify-center rounded-[8px] border border-[#e6e8ea] bg-white px-3 text-[13px] font-medium text-[#161618] shadow-[0_1px_2px_rgba(0,0,0,0.05)] transition-colors hover:bg-[#fafafa] focus-visible:outline-[#161618]"
                  onClick={() => {
                    setIsVerifyingOtp(false);
                    setOtpCode("");
                  }}
                >
                  Edit Email
                </button>
              </div>
            </div>
          )}
        </form>

        {/* Toggle between Login and Register */}
        {!isVerifyingOtp && (
          <div className="border-t border-[#f0f0f0] bg-[#fafafa]/70 px-6 py-3.5 text-center">
            <button
              type="button"
              className="cursor-pointer rounded-md bg-transparent text-[13px] font-medium text-[#167e4b] transition-colors hover:text-[#12693e] hover:underline focus-visible:outline-[#167e4b]"
              onClick={() => {
                setIsRegistering(!isRegistering);
                setErrorMsg("");
                setSuccessMsg("");
              }}
            >
              {isRegistering ? "Already have an account? Log in" : "Need an account? Register"}
            </button>
          </div>
        )}
      </div>

      <p className="mt-5 text-xs text-[#707070]">Kashmir Academic</p>
    </div>
  );
}
