import React, { useEffect, useState } from 'react';
import { ApiError } from '../services/apiClient';
import { registerApi, verifyOtpApi } from '../services/authApi';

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
          if (
            cooldownSeconds > 0 &&
            normalizedEmail === otpEmail
          ) {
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

  return (
    <div className="flex min-h-screen items-center justify-center">
      <div className="relative w-full max-w-[400px] animate-card-enter rounded-[20px] border border-card-border bg-card-bg p-8 shadow-card transition-all duration-[220ms] ease-[cubic-bezier(0.16,1,0.3,1)] hover:border-[#cbd5e1] hover:shadow-card-hover max-[600px]:rounded-[14px]">
        <h2 className="mb-6 text-center text-[1.5rem] font-bold text-text-primary">
          {!isRegistering ? "FeeEase Login" : (!isVerifyingOtp ? "Create Account" : "Verify Your Email")}
        </h2>
        
        {/* Status banners for errors and successes */}
        {(errorMsg || (!successMsg && sessionMessage)) && (
          <div className="my-3 flex items-center justify-between gap-2 rounded-[8px] border border-warning-border bg-warning-bg px-[0.85rem] py-[0.55rem] text-[0.82rem] font-semibold text-warning-text">
            {errorMsg || sessionMessage}
          </div>
        )}
        
        {successMsg && (
          <div className="my-3 flex items-center gap-2 rounded-[8px] border border-success-border bg-success-bg px-[0.85rem] py-[0.55rem] text-[0.82rem] font-semibold text-success-text">
            {successMsg}
          </div>
        )}

        <form onSubmit={handleSubmit} className="flex flex-col gap-4">
          
          {/* Email input (locked when verifying OTP) */}
          <div className="flex w-full flex-col gap-[0.4rem]">
            <label className="text-[0.72rem] font-extrabold uppercase tracking-[0.05em] text-text-secondary">Email Address</label>
            <input
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="min-h-[44px] w-full rounded-[14px] border border-input-border bg-input-bg px-4 py-3 font-sans text-[16px] font-semibold text-text-primary outline-none transition-all duration-[160ms] ease-in-out focus:border-emerald-primary focus:bg-white focus:shadow-[0_0_0_3px_rgba(16,185,129,0.15)]"
              required
              disabled={isVerifyingOtp}
            />
          </div>
          
          {/* Password input (hidden when verifying OTP) */}
          {!isVerifyingOtp && (
            <div className="flex w-full flex-col gap-[0.4rem]">
              <label className="text-[0.72rem] font-extrabold uppercase tracking-[0.05em] text-text-secondary">Password</label>
              <input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="min-h-[44px] w-full rounded-[14px] border border-input-border bg-input-bg px-4 py-3 font-sans text-[16px] font-semibold text-text-primary outline-none transition-all duration-[160ms] ease-in-out focus:border-emerald-primary focus:bg-white focus:shadow-[0_0_0_3px_rgba(16,185,129,0.15)]"
                minLength={isRegistering ? 8 : undefined}
                required
              />
              {isRegistering && (
                <small className="mt-1 text-[0.8rem] text-text-secondary">
                  Use at least 8 characters with letters and numbers.
                </small>
              )}
            </div>
          )}

          {/* 6-Digit OTP Code Input */}
          {isRegistering && isVerifyingOtp && (
            <div className="flex w-full flex-col gap-[0.4rem]">
              <label className="text-[0.72rem] font-extrabold uppercase tracking-[0.05em] text-text-secondary">6-Digit Verification Code</label>
              <input
                type="text"
                maxLength={6}
                value={otpCode}
                onChange={(e) => setOtpCode(e.target.value)}
                placeholder="e.g. 123456"
                className="min-h-[44px] w-full rounded-[14px] border border-input-border bg-input-bg px-4 py-3 text-center font-sans text-[1.25rem] font-semibold tracking-[4px] text-text-primary outline-none transition-all duration-[160ms] ease-in-out focus:border-emerald-primary focus:bg-white focus:shadow-[0_0_0_3px_rgba(16,185,129,0.15)]"
                required
                autoFocus
              />
            </div>
          )}

          {/* Action Button */}
          <button
            type="submit"
            disabled={isLoading}
            className="mt-4 inline-flex min-h-[44px] cursor-pointer items-center justify-center gap-2 rounded-[14px] border-0 bg-emerald-gradient px-[1.35rem] py-3 font-sans text-[0.9rem] font-extrabold text-white shadow-emerald-glow transition-all duration-[160ms] ease-in-out hover:-translate-y-px hover:shadow-emerald-glow-hover hover:brightness-105 active:translate-y-px active:brightness-[0.96] disabled:translate-y-0 disabled:cursor-not-allowed disabled:bg-[#cbd5e1] disabled:bg-none disabled:text-[#64748b] disabled:opacity-45 disabled:shadow-none"
          >
            {isLoading ? "Please wait..." : (
              !isRegistering ? "Login" :
              !isVerifyingOtp ? "Register & Send Verification Code" : "Verify & Enter FeeEase"
            )}
          </button>

          {/* Resend and Back controls during OTP verification */}
          {isRegistering && isVerifyingOtp && (
            <div className="mt-2 flex flex-col gap-[0.65rem]">
              <p className="m-0 text-center text-[0.85rem] text-text-secondary" role="status" aria-live="polite">
                {cooldownSeconds > 0
                  ? `You can request another OTP after ${cooldownSeconds} seconds.`
                  : "You can request another OTP now."}
              </p>
              <div className="flex justify-between">
                <button
                  type="button"
                  className="inline-flex min-h-[34px] cursor-pointer items-center justify-center gap-2 rounded-[14px] border border-input-border bg-[#f1f5f9] px-[0.95rem] py-[0.45rem] font-sans text-[0.78rem] font-extrabold text-text-primary shadow-none transition-all duration-[160ms] ease-in-out hover:bg-[#e2e8f0] disabled:cursor-not-allowed disabled:bg-[#cbd5e1] disabled:text-[#64748b] disabled:opacity-45"
                  onClick={handleResendOtp}
                  disabled={isLoading || cooldownSeconds > 0}
                >
                  {cooldownSeconds > 0 ? `Resend in ${cooldownSeconds}s` : "Resend Code"}
                </button>
                <button
                  type="button"
                  className="inline-flex min-h-[34px] cursor-pointer items-center justify-center gap-2 rounded-[14px] border border-input-border bg-[#f1f5f9] px-[0.95rem] py-[0.45rem] font-sans text-[0.78rem] font-extrabold text-text-primary shadow-none transition-all duration-[160ms] ease-in-out hover:bg-[#e2e8f0]"
                  onClick={() => { setIsVerifyingOtp(false); setOtpCode(""); }}
                >
                  Edit Email
                </button>
              </div>
            </div>
          )}
        </form>

        {/* Toggle between Login and Register */}
        {!isVerifyingOtp && (
          <div className="mt-6 text-center">
            <button
              type="button"
              className="inline-flex min-h-[34px] cursor-pointer items-center justify-center gap-2 rounded-[14px] border border-input-border bg-[#f1f5f9] px-[0.95rem] py-[0.45rem] font-sans text-[0.78rem] font-extrabold text-text-primary shadow-none transition-all duration-[160ms] ease-in-out hover:bg-[#e2e8f0]"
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
    </div>
  );
}
