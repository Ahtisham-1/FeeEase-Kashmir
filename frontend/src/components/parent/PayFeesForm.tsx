import { useState } from "react";
import type { Student } from "../../types";
import { useModalBehavior } from "../../hooks/useModalBehavior";
import { formatRupees } from "../../utils/format";
import { WalletIcon, XIcon, ShieldIcon, CheckIcon, CheckCircleIcon } from "../common/Icons";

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
    <section
      className="w-full max-w-[560px] overflow-hidden rounded-[12px] border border-[#e6e8ea] bg-white shadow-[0_1px_2px_rgba(0,0,0,0.05)]"
      role="region"
      aria-label="Fee Payment Form"
    >
      <div className="flex items-center gap-2.5 border-b border-[#f0f0f0] px-5 py-4">
        <WalletIcon className="size-4 shrink-0 text-[#525252]" />
        <div className="min-w-0">
          <h2 className="text-[16px] font-semibold tracking-[-0.015em] text-[#161618]">
            Submit Fee Payment
          </h2>
          {student && (
            <p className="text-xs text-[#707070] tabular-nums">
              {student.name} · Class {student.gradeName} · Balance due: {formatRupees(netPendingBalance)}
            </p>
          )}
        </div>
      </div>

      <form onSubmit={handleInitiatePayment} className="flex flex-col gap-4 px-5 py-5">
        <div className="flex flex-col gap-1.5">
          <label
            htmlFor="payment-amount-input"
            className="text-xs font-medium text-[#525252]"
          >
            Enter payment amount (₹)
          </label>
          <div className="relative flex w-full items-center">
            <span className="pointer-events-none absolute left-3 text-sm font-medium text-[#707070]">
              ₹
            </span>
            <input
              id="payment-amount-input"
              type="number"
              className="h-10 w-full rounded-[8px] border border-[#e6e8ea] bg-white pl-7 pr-3 text-sm font-medium text-[#161618] placeholder:text-[#707070] shadow-[0_1px_2px_rgba(0,0,0,0.03)] tabular-nums outline-none transition-[border-color,box-shadow] duration-150 focus:border-[#161618] focus:ring-2 focus:ring-[#161618]/10 disabled:cursor-not-allowed disabled:bg-[#fafafa] disabled:text-[#707070]"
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

        {/* Real-time Payment Impact Preview */}
        {!isFormDisabled && numericAmount > 0 && numericAmount <= netPendingBalance && (
          <div
            className={`flex flex-wrap items-center justify-between gap-2 rounded-[8px] border px-3.5 py-2.5 text-xs ${
              remainingAfterPayment === 0
                ? "border-[#cfe9da] bg-[#f0faf4] text-[#167e4b]"
                : "border-[#fde68a] bg-[#fffbeb] text-[#b45309]"
            }`}
          >
            <span className="font-medium">Remaining Dues After Payment:</span>
            <strong className="font-semibold tabular-nums">
              ₹{remainingAfterPayment.toLocaleString("en-IN")} {remainingAfterPayment === 0 ? "(Fully Cleared)" : ""}
            </strong>
          </div>
        )}

        {validationErrorMessage && (
          <div
            className="rounded-[8px] border border-[#fbe3e3] bg-[#fbf2f0] px-3.5 py-2.5 text-xs font-medium text-[#b91c1c]"
            role="alert"
          >
            {validationErrorMessage}
          </div>
        )}

        <button
          type="submit"
          className="inline-flex h-10 w-full cursor-pointer items-center justify-center gap-2 rounded-[8px] border border-[#167e4b] bg-[#167e4b] px-4 text-sm font-medium text-white shadow-[0_1px_2px_rgba(0,0,0,0.05)] transition-colors duration-150 hover:border-[#12693e] hover:bg-[#12693e] focus-visible:outline-[#167e4b] disabled:pointer-events-none disabled:opacity-50"
          disabled={isFormDisabled || !paymentAmountInput}
        >
          <WalletIcon className="size-4 shrink-0" />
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
          className="fixed inset-0 z-50 flex animate-overlay-fade-in items-center justify-center bg-black/35 p-4 backdrop-blur-[2px]"
          onClick={handleCancelPayment}
          role="dialog"
          aria-modal="true"
          aria-labelledby="modal-confirm-title"
        >
          <div
            className="thin-scrollbar max-h-[calc(100dvh-2rem)] w-full max-w-[460px] animate-modal-pop-in overflow-y-auto rounded-[16px] border border-[#e6e8ea] bg-white shadow-[0_20px_40px_-8px_rgba(0,0,0,0.16)]"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-start justify-between gap-3 border-b border-[#f0f0f0] px-6 py-4">
              <div>
                <h3
                  id="modal-confirm-title"
                  className="text-[16px] font-semibold tracking-[-0.015em] text-[#161618]"
                >
                  Confirm fee payment
                </h3>
                <p className="mt-0.5 text-xs text-[#707070]">
                  You are authorizing an online school fee payment for:
                </p>
              </div>
              <button
                type="button"
                className="grid size-8 shrink-0 cursor-pointer place-items-center rounded-[8px] text-[#525252] transition-colors hover:bg-black/[0.05] hover:text-[#161618] focus-visible:outline-[#161618] disabled:pointer-events-none disabled:opacity-45"
                onClick={handleCancelPayment}
                disabled={isProcessingPayment}
                aria-label="Close confirmation dialog"
              >
                <XIcon className="size-4" />
              </button>
            </div>

            <div className="flex flex-col gap-3.5 px-6 py-5">
              <div className="flex flex-col gap-1 rounded-[10px] border border-[#e6e8ea] bg-[#fafafa] p-4">
                <span className="text-xs font-medium text-[#707070]">
                  Student beneficiary
                </span>
                <strong className="text-sm font-semibold text-[#161618]">
                  {student?.name} (Class {student?.gradeName})
                </strong>
                <span className="mt-1 text-[26px] font-semibold leading-8 tracking-[-0.02em] text-[#161618] tabular-nums">
                  ₹{Number(paymentAmountInput).toLocaleString("en-IN")}
                </span>
                <span
                  className={`mt-1 inline-flex items-center gap-1.5 text-xs font-medium ${
                    remainingAfterPayment === 0 ? "text-[#167e4b]" : "text-[#b45309]"
                  }`}
                >
                  {remainingAfterPayment === 0 ? (
                    <>
                      <CheckCircleIcon className="size-3.5 shrink-0" />
                      <span>This will clear all pending monthly obligations!</span>
                    </>
                  ) : (
                    <span>Remaining Debt After Payment: ₹{remainingAfterPayment.toLocaleString("en-IN")}</span>
                  )}
                </span>
              </div>

              {submissionErrorMessage && (
                <div
                  className="rounded-[8px] border border-[#fbe3e3] bg-[#fbf2f0] px-3.5 py-2.5 text-xs font-medium text-[#b91c1c]"
                  role="alert"
                >
                  {submissionErrorMessage}
                </div>
              )}

              <p className="flex items-center gap-2 text-xs text-[#707070]">
                <ShieldIcon className="size-3.5 shrink-0 text-[#525252]" />
                <span>Encrypted Banking Gateway · Instant Ledger Settlement</span>
              </p>
            </div>

            <div className="flex justify-end gap-2 border-t border-[#f0f0f0] bg-[#fafafa]/70 px-6 py-3.5 max-[440px]:flex-col-reverse">
              <button
                type="button"
                className="inline-flex h-9 cursor-pointer items-center justify-center gap-1.5 rounded-[8px] border border-[#e6e8ea] bg-white px-4 text-[13px] font-medium text-[#161618] shadow-[0_1px_2px_rgba(0,0,0,0.05)] transition-colors hover:bg-[#fafafa] focus-visible:outline-[#161618] disabled:pointer-events-none disabled:opacity-45 max-[440px]:w-full"
                onClick={handleCancelPayment}
                disabled={isProcessingPayment}
              >
                <span>Cancel</span>
              </button>

              <button
                type="button"
                className="inline-flex h-9 cursor-pointer items-center justify-center gap-1.5 rounded-[8px] border border-[#167e4b] bg-[#167e4b] px-4 text-[13px] font-medium text-white shadow-[0_1px_2px_rgba(0,0,0,0.05)] transition-colors hover:border-[#12693e] hover:bg-[#12693e] focus-visible:outline-[#167e4b] disabled:pointer-events-none disabled:opacity-50 max-[440px]:w-full"
                onClick={handleConfirmAndProceedPayment}
                disabled={isProcessingPayment}
              >
                {isProcessingPayment ? (
                  <>
                    <span
                      className="size-3.5 shrink-0 animate-btn-spin rounded-full border-2 border-white/35 border-t-white"
                      aria-hidden="true"
                    />
                    <span>Processing…</span>
                  </>
                ) : (
                  <>
                    <CheckIcon className="size-3.5 shrink-0" />
                    <span>Proceed & Pay</span>
                  </>
                )}
              </button>
            </div>
          </div>
        </div>
      )}
    </section>
  );
}

export default PayFeesForm;
