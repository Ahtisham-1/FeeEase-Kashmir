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
      className="w-full max-w-[560px] overflow-hidden rounded-[12px] border border-[#e6e8ea] bg-white shadow-[0_1px_2px_rgba(0,0,0,0.05)]"
      aria-label="Connect to school"
    >
      <div className="flex items-start gap-2.5 border-b border-[#f0f0f0] px-5 py-4">
        <SchoolIcon className="mt-0.5 size-4 shrink-0 text-[#525252]" />
        <div>
          <h2 className="text-[16px] font-semibold leading-tight tracking-[-0.015em] text-[#161618]">
            Verify your phone number
          </h2>
          <p className="mt-0.5 text-[13px] text-[#707070]">
            Verify your registered phone number to find your school records.
          </p>
        </div>
      </div>

      <form
        className="flex flex-col gap-4 px-5 py-5"
        onSubmit={(event) => {
          event.preventDefault();
          handleSendOtp();
        }}
      >
        <div className="flex flex-col gap-1.5">
          <label
            htmlFor="parent-phone"
            className="text-xs font-medium text-[#525252]"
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
            className="h-10 w-full rounded-[8px] border border-[#e6e8ea] bg-white px-3 text-sm font-normal text-[#161618] placeholder:text-[#707070] shadow-[0_1px_2px_rgba(0,0,0,0.03)] outline-none transition-[border-color,box-shadow] duration-150 focus:border-[#161618] focus:ring-2 focus:ring-[#161618]/10"
            required
          />
        </div>

        {!otpSent ? (
          <button
            type="submit"
            className="inline-flex h-10 w-full cursor-pointer items-center justify-center rounded-[8px] border border-[#167e4b] bg-[#167e4b] px-4 text-sm font-medium text-white shadow-[0_1px_2px_rgba(0,0,0,0.05)] transition-colors duration-150 hover:border-[#12693e] hover:bg-[#12693e] focus-visible:outline-[#167e4b]"
          >
            Send OTP
          </button>
        ) : (
          <>
            <div className="flex flex-col gap-1.5">
              <label
                htmlFor="parent-otp"
                className="text-xs font-medium text-[#525252]"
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
                className="h-11 w-full rounded-[8px] border border-[#e6e8ea] bg-white pl-[calc(0.75rem+0.28em)] pr-3 text-center font-mono text-[18px] font-semibold tracking-[0.28em] text-[#161618] placeholder:pl-0 placeholder:font-sans placeholder:text-sm placeholder:font-normal placeholder:tracking-normal placeholder:text-[#707070] shadow-[0_1px_2px_rgba(0,0,0,0.03)] tabular-nums outline-none transition-[border-color,box-shadow] duration-150 focus:border-[#161618] focus:ring-2 focus:ring-[#161618]/10"
                required
              />
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={handleVerifyOtp}
                className="inline-flex h-10 cursor-pointer items-center justify-center rounded-[8px] border border-[#167e4b] bg-[#167e4b] px-4 text-sm font-medium text-white shadow-[0_1px_2px_rgba(0,0,0,0.05)] transition-colors duration-150 hover:border-[#12693e] hover:bg-[#12693e] focus-visible:outline-[#167e4b]"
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
                className="inline-flex h-10 cursor-pointer items-center justify-center rounded-[8px] border border-[#e6e8ea] bg-white px-4 text-sm font-medium text-[#161618] shadow-[0_1px_2px_rgba(0,0,0,0.05)] transition-colors duration-150 hover:bg-[#fafafa] focus-visible:outline-[#161618]"
              >
                Change phone number
              </button>
            </div>
          </>
        )}

        {message && (
          <p
            className="rounded-[8px] border border-[#e6e8ea] bg-[#fafafa] px-3.5 py-2.5 text-[13px] text-[#525252]"
            role="status"
            aria-live="polite"
          >
            {message}
          </p>
        )}
      </form>
    </section>
  );
}
