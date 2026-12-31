import { useState } from "react";
import type { Student } from "../../types";
import { useModalBehavior } from "../../hooks/useModalBehavior";
import { WalletIcon, XIcon, ShieldIcon, CheckIcon } from "../common/Icons";

export interface PayFeesFormProps {
  student: Student | undefined;
  netPendingBalance: number;
  /** Async handler: resolves on success, throws with a readable message on failure. */
  onPayFee: (amount: number, idempotencyKey: string) => Promise<void>;
}

export function PayFeesForm({
  student,
  netPendingBalance,
  onPayFee,
}: PayFeesFormProps) {
  const [paymentAmountInput, setPaymentAmountInput] = useState<string>("");
  const [isConfirmationModalOpen, setIsConfirmationModalOpen] = useState(false);
  const [validationErrorMessage, setValidationErrorMessage] = useState<string | null>(null);
  const [submissionErrorMessage, setSubmissionErrorMessage] = useState<string | null>(null);
  const [isProcessingPayment, setIsProcessingPayment] = useState(false);
  const [attemptIdempotencyKey, setAttemptIdempotencyKey] = useState<string | null>(null);

  const numericAmount = Number(paymentAmountInput) || 0;
  const remainingAfterPayment = Math.max(0, netPendingBalance - numericAmount);

  function handleInitiatePayment(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setValidationErrorMessage(null);
    setSubmissionErrorMessage(null);

    const validAmount = Number(paymentAmountInput);

    if (isNaN(validAmount) || validAmount <= 0) {
      setValidationErrorMessage("Please enter a valid positive payment amount.");
      return;
    }

    if (netPendingBalance <= 0) {
      setValidationErrorMessage("No pending fee balance remaining for this student.");
      return;
    }

    if (validAmount > netPendingBalance) {
      setValidationErrorMessage(
        `Payment amount cannot exceed the pending balance of ₹${netPendingBalance.toLocaleString("en-IN")}.`
      );
      return;
    }

    setAttemptIdempotencyKey(crypto.randomUUID());
    setIsConfirmationModalOpen(true);
  }

  function handleCancelPayment() {
    if (isProcessingPayment) return;
    setAttemptIdempotencyKey(null);
    setIsConfirmationModalOpen(false);
  }

  useModalBehavior(isConfirmationModalOpen, handleCancelPayment);

  async function handleConfirmAndProceedPayment() {
    if (isProcessingPayment) return;

    const validAmount = Number(paymentAmountInput);
    const idempotencyKey = attemptIdempotencyKey ?? crypto.randomUUID();
    if (!attemptIdempotencyKey) {
      setAttemptIdempotencyKey(idempotencyKey);
    }
    setIsProcessingPayment(true);
    setSubmissionErrorMessage(null);

    try {
      await onPayFee(validAmount, idempotencyKey);
      setPaymentAmountInput("");
      setAttemptIdempotencyKey(null);
      setIsConfirmationModalOpen(false);
    } catch (error) {
      setSubmissionErrorMessage(
        error instanceof Error
          ? error.message
          : "The payment could not be completed. Please try again.",
      );
    } finally {
      setIsProcessingPayment(false);
    }
  }

  const isFormDisabled = !student || netPendingBalance <= 0;

  return (
    <div
      className="relative flex min-h-[230px] w-full animate-card-enter flex-col justify-start rounded-[20px] border border-card-border bg-card-bg p-7 shadow-card transition-all duration-[220ms] ease-[cubic-bezier(0.16,1,0.3,1)] hover:border-[#cbd5e1] hover:shadow-card-hover max-[960px]:min-h-0 max-[600px]:rounded-[14px] max-[600px]:px-4 max-[600px]:py-5"
      role="region"
      aria-label="Fee Payment Form"
    >
      <div className="mb-5 flex flex-wrap items-center justify-center gap-2 text-center text-[0.82rem] font-extrabold uppercase tracking-[0.05em] text-emerald-dark max-[480px]:mb-4 max-[480px]:text-[0.78rem]">
        <WalletIcon className="size-[18px] shrink-0 text-emerald-primary" />
        <span>SUBMIT FEE PAYMENT</span>
      </div>

      <form onSubmit={handleInitiatePayment}>
        <div className="flex w-full flex-col gap-[0.4rem]">
          <label
            htmlFor="payment-amount-input"
            className="text-[0.72rem] font-extrabold uppercase tracking-[0.05em] text-text-secondary"
          >
            ENTER PAYMENT AMOUNT (₹)
          </label>
          <div className="relative flex w-full items-center">
            <span className="pointer-events-none absolute left-4 text-[1rem] font-extrabold text-emerald-dark">
              ₹
            </span>
            <input
              id="payment-amount-input"
              type="number"
              className="min-h-[44px] w-full rounded-[14px] border border-input-border bg-input-bg py-3 pl-[2.2rem] pr-4 font-sans text-[16px] font-semibold text-text-primary outline-none transition-all duration-[160ms] ease-in-out focus:border-emerald-primary focus:bg-white focus:shadow-[0_0_0_3px_rgba(16,185,129,0.15)]"
              placeholder={isFormDisabled ? "0" : "Enter amount to pay"}
              value={paymentAmountInput}
              onChange={(e) => {
                setPaymentAmountInput(e.target.value);
                if (validationErrorMessage) setValidationErrorMessage(null);
              }}
              min="1"
              max={netPendingBalance}
              disabled={isFormDisabled}
            />
          </div>
        </div>

        {/* Real-time Payment Impact Preview (Parent Satisfaction) */}
        {!isFormDisabled && numericAmount > 0 && numericAmount <= netPendingBalance && (
          <div className="mb-1 mt-2 flex items-center justify-between rounded-[8px] border border-success-border bg-emerald-light px-[0.85rem] py-[0.65rem] text-[0.8rem]">
            <span className="font-semibold text-text-secondary">Remaining Dues After Payment:</span>
            <strong
              className={`text-[0.88rem] font-extrabold tabular-nums ${
                remainingAfterPayment === 0 ? "text-emerald-dark" : "text-amber-primary"
              }`}
            >
              ₹{remainingAfterPayment.toLocaleString("en-IN")} {remainingAfterPayment === 0 ? "(Fully Cleared)" : ""}
            </strong>
          </div>
        )}

        {validationErrorMessage && (
          <div
            className="rounded-[8px] border border-danger-border bg-danger-bg px-4 py-[0.65rem] text-[0.82rem] font-semibold text-danger-text"
            role="alert"
          >
            {validationErrorMessage}
          </div>
        )}

        <button
          type="submit"
          className="inline-flex min-h-[44px] w-full cursor-pointer items-center justify-center gap-2 rounded-[14px] border-0 bg-emerald-gradient px-[1.35rem] py-3 font-sans text-[0.9rem] font-extrabold text-white shadow-emerald-glow transition-all duration-[160ms] ease-in-out hover:-translate-y-px hover:shadow-emerald-glow-hover hover:brightness-105 active:translate-y-px active:brightness-[0.96] disabled:translate-y-0 disabled:cursor-not-allowed disabled:bg-[#cbd5e1] disabled:bg-none disabled:text-[#64748b] disabled:opacity-45 disabled:shadow-none"
          disabled={isFormDisabled || !paymentAmountInput}
        >
          <WalletIcon className="size-[18px] shrink-0" />
          <span>
            {netPendingBalance <= 0
              ? "All Fees Cleared"
              : `Proceed to Pay ₹${Number(paymentAmountInput) || 0}`}
          </span>
        </button>
      </form>

      {/* Confirmation Modal */}
      {isConfirmationModalOpen && (
        <div
          className="fixed inset-0 z-[1000] flex animate-overlay-fade-in items-center justify-center bg-slate-900/45 p-4 backdrop-blur-[8px]"
          onClick={handleCancelPayment}
          role="dialog"
          aria-modal="true"
          aria-labelledby="modal-confirm-title"
        >
          <div
            className="thin-scrollbar max-h-[90vh] w-full max-w-[480px] animate-modal-pop-in overflow-y-auto rounded-[20px] border border-input-border bg-white p-[1.85rem] shadow-modal max-[480px]:rounded-[14px] max-[480px]:px-4 max-[480px]:py-5"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="mb-[1.15rem]">
              <h3
                id="modal-confirm-title"
                className="text-[1.1rem] font-extrabold tracking-[-0.02em] text-text-primary"
              >
                CONFIRM FEE PAYMENT
              </h3>
            </div>

            <div>
              <p className="mb-3 text-[0.85rem] text-text-secondary">
                You are authorizing an online school fee payment for:
              </p>

              <div className="my-4 flex flex-col gap-[0.3rem] rounded-[14px] border border-success-border bg-emerald-light p-[1.15rem]">
                <span className="text-[0.7rem] font-extrabold uppercase tracking-[0.05em] text-emerald-dark">
                  STUDENT BENEFICIARY:
                </span>
                <strong className="text-[1rem] text-text-primary">
                  {student?.name} (Class {student?.gradeName})
                </strong>
                <span className="text-[clamp(1.3rem,4vw,1.7rem)] font-black tracking-[-0.03em] text-emerald-dark tabular-nums">
                  ₹{Number(paymentAmountInput).toLocaleString("en-IN")}
                </span>
                <span className="text-[0.76rem] font-bold text-emerald-dark">
                  {remainingAfterPayment === 0 ? "✅ This will clear all pending monthly obligations!" : `Remaining Debt After Payment: ₹${remainingAfterPayment.toLocaleString("en-IN")}`}
                </span>
              </div>

              {submissionErrorMessage && (
                <div
                  className="rounded-[8px] border border-danger-border bg-danger-bg px-4 py-[0.65rem] text-[0.82rem] font-semibold text-danger-text"
                  role="alert"
                >
                  {submissionErrorMessage}
                </div>
              )}

              <p className="flex items-center gap-[0.4rem] text-[0.76rem] text-text-secondary">
                <ShieldIcon className="size-4 shrink-0 text-emerald-dark" />
                <span>Encrypted Banking Gateway • Instant Ledger Settlement</span>
              </p>
            </div>

            <div className="mt-5 flex gap-3 max-[440px]:flex-col-reverse">
              <button
                type="button"
                className="inline-flex min-h-[44px] cursor-pointer items-center justify-center gap-[0.45rem] whitespace-nowrap rounded-full border-0 bg-[#f1f5f9] px-[1.15rem] py-2 font-sans text-[0.82rem] font-bold text-text-primary shadow-none transition-all duration-[160ms] ease-in-out hover:bg-[#e2e8f0] disabled:cursor-not-allowed disabled:bg-[#cbd5e1] disabled:text-[#64748b] disabled:opacity-45 max-[440px]:w-full"
                onClick={handleCancelPayment}
                disabled={isProcessingPayment}
              >
                <XIcon className="size-[18px] shrink-0" />
                <span>Cancel</span>
              </button>

              <button
                type="button"
                className="inline-flex min-h-[44px] cursor-pointer items-center justify-center gap-2 rounded-[14px] border-0 bg-emerald-gradient px-[1.35rem] py-3 font-sans text-[0.9rem] font-extrabold text-white shadow-emerald-glow transition-all duration-[160ms] ease-in-out hover:-translate-y-px hover:shadow-emerald-glow-hover hover:brightness-105 active:translate-y-px active:brightness-[0.96] disabled:translate-y-0 disabled:cursor-not-allowed disabled:bg-[#cbd5e1] disabled:bg-none disabled:text-[#64748b] disabled:opacity-45 disabled:shadow-none max-[440px]:w-full"
                onClick={handleConfirmAndProceedPayment}
                disabled={isProcessingPayment}
              >
                {isProcessingPayment ? (
                  <>
                    <span
                      className="size-[15px] shrink-0 animate-btn-spin rounded-full border-2 border-white/35 border-t-white"
                      aria-hidden="true"
                    />
                    <span>Processing…</span>
                  </>
                ) : (
                  <>
                    <CheckIcon className="size-[18px] shrink-0" />
                    <span>Proceed & Pay</span>
                  </>
                )}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
export default PayFeesForm;
