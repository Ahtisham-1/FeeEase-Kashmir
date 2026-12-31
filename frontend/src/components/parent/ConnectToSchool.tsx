import { useState } from "react";
import { sendPhoneOtpApi, verifyPhoneOtpApi } from "../../services/authApi";
import { SchoolIcon } from "../common/Icons";

export default function ConnectToSchool() {
  const [phone, setPhone] = useState("");
  const [otp, setOtp] = useState("");
  const [otpSent, setOtpSent] = useState(false);
  const [message, setMessage] = useState("");

  async function handleSendOtp() {
    if (!phone.trim()) {
      setMessage("Please enter your phone number.");
      return;
    }
    setMessage("");
    try {
      const response = await sendPhoneOtpApi(phone.trim());
      setOtpSent(true);
      setMessage(response.message);
    } catch (error) {
      setMessage(
        error instanceof Error
          ? error.message
          : "Could not send the verification code",
      );
    }
  }

  async function handleVerifyOtp() {
    if (!otp.trim()) {
      setMessage("Please enter the OTP.");
      return;
    }
    setMessage("");

    try {
      const response = await verifyPhoneOtpApi(phone.trim(), otp.trim());
      setMessage(response.message);
      window.setTimeout(() => window.location.reload(), 500);
    } catch (error) {
      setMessage(
        error instanceof Error
          ? error.message
          : "Could not verify the phone number",
      );
    }
  }

  return (
    <section
      className="relative min-h-[230px] w-full animate-card-enter rounded-[20px] border border-card-border bg-card-bg p-7 shadow-card transition-all duration-[220ms] ease-[cubic-bezier(0.16,1,0.3,1)] hover:border-[#cbd5e1] hover:shadow-card-hover max-[600px]:rounded-[14px] max-[600px]:px-4 max-[600px]:py-5"
      aria-label="Connect to school"
    >
      <div className="mb-[0.9rem] flex flex-wrap items-center gap-2 text-[0.82rem] font-extrabold uppercase tracking-[0.05em] text-emerald-dark max-[480px]:text-[0.78rem]">
        <SchoolIcon className="size-[18px] shrink-0 text-emerald-primary" />
        <span>CONNECT TO YOUR SCHOOL</span>
      </div>

      <h2 className="mb-[0.35rem] text-[1.35rem] leading-[1.25] text-text-primary">
        Verify your phone number
      </h2>

      <p className="mb-5 text-[0.9rem] text-text-secondary">
        Verify your registered phone number to find your school records.
      </p>

      <form
        className="flex flex-col gap-[0.9rem]"
        onSubmit={(event) => {
          event.preventDefault();
          handleSendOtp();
        }}
      >
        <div>
          <label
            htmlFor="parent-phone"
            className="text-[0.72rem] font-extrabold uppercase tracking-[0.05em] text-text-secondary"
          >
            Phone number
          </label>

          <input
            id="parent-phone"
            type="tel"
            autoComplete="tel"
            value={phone}
            onChange={(event) => setPhone(event.target.value)}
            placeholder="Enter your registered phone number"
            className="min-h-[44px] w-full rounded-[14px] border border-input-border bg-input-bg px-4 py-3 font-sans text-[16px] font-semibold text-text-primary outline-none transition-all duration-[160ms] ease-in-out focus:border-emerald-primary focus:bg-white focus:shadow-[0_0_0_3px_rgba(16,185,129,0.15)]"
            required
          />
        </div>

        {!otpSent ? (
          <button
            type="submit"
            className="inline-flex min-h-[44px] w-full cursor-pointer items-center justify-center gap-2 rounded-[14px] border-0 bg-emerald-gradient px-[1.35rem] py-3 font-sans text-[0.9rem] font-extrabold text-white shadow-emerald-glow transition-all duration-[160ms] ease-in-out hover:-translate-y-px hover:shadow-emerald-glow-hover hover:brightness-105 active:translate-y-px active:brightness-[0.96]"
          >
            Send OTP
          </button>
        ) : (
          <>
            <div>
              <label
                htmlFor="parent-otp"
                className="text-[0.72rem] font-extrabold uppercase tracking-[0.05em] text-text-secondary"
              >
                Verification code
              </label>

              <input
                id="parent-otp"
                type="text"
                inputMode="numeric"
                autoComplete="one-time-code"
                value={otp}
                onChange={(event) =>
                  setOtp(event.target.value.replace(/\D/g, "").slice(0, 6))
                }
                placeholder="Enter 6-digit OTP"
                maxLength={6}
                className="min-h-[44px] w-full rounded-[14px] border border-input-border bg-input-bg px-4 py-3 font-sans text-[16px] font-extrabold tracking-[0.18em] text-text-primary outline-none transition-all duration-[160ms] ease-in-out focus:border-emerald-primary focus:bg-white focus:shadow-[0_0_0_3px_rgba(16,185,129,0.15)]"
                required
              />
            </div>

            <button
              type="button"
              onClick={handleVerifyOtp}
              className="inline-flex min-h-[44px] cursor-pointer self-start items-center justify-center gap-2 rounded-[14px] border-0 bg-emerald-gradient px-[1.35rem] py-3 font-sans text-[0.9rem] font-extrabold text-white shadow-emerald-glow transition-all duration-[160ms] ease-in-out hover:-translate-y-px hover:shadow-emerald-glow-hover hover:brightness-105 active:translate-y-px active:brightness-[0.96]"
            >
              Verify OTP
            </button>

            <button
              type="button"
              onClick={() => {
                setOtpSent(false);
                setOtp("");
                setMessage("");
              }}
              className="inline-flex min-h-[40px] cursor-pointer self-start items-center justify-center gap-2 rounded-[14px] border border-input-border bg-transparent px-4 py-[0.55rem] font-sans text-[0.9rem] font-extrabold text-emerald-dark shadow-none transition-all duration-[160ms] ease-in-out hover:bg-emerald-light hover:text-emerald-deeper"
            >
              Change phone number
            </button>
          </>
        )}

        {message && (
          <p className="text-[0.85rem] text-text-secondary" role="status" aria-live="polite">
            {message}
          </p>
        )}
      </form>
    </section>
  );
}
