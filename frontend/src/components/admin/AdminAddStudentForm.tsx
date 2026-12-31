import { useEffect, useState } from "react";
import type { NewStudentData } from "../../types";
import { PlusIcon, BusIcon, XIcon } from "../common/Icons";

export interface AdminAddStudentFormProps {
  classGrade: string[];
  isOpen: boolean;
  onClose: () => void;
  onAddStudent: (data: NewStudentData) => void | Promise<void>;
  onClassChange?: (grade: string) => void;
}

const inputClass =
  "h-10 w-full rounded-[8px] border border-[#e6e8ea] bg-white px-3 text-sm font-normal text-[#161618] placeholder:text-[#707070] shadow-[0_1px_2px_rgba(0,0,0,0.03)] outline-none transition-[border-color,box-shadow] duration-150 focus:border-[#161618] focus:ring-2 focus:ring-[#161618]/10";

const labelClass = "text-xs font-medium text-[#525252]";

export function AdminAddStudentForm({
  classGrade,
  isOpen,
  onClose,
  onAddStudent,
  onClassChange,
}: AdminAddStudentFormProps) {
  const [selectedGrade, setSelectedGrade] = useState(classGrade[0] || "1st");
  const [studentFullName, setStudentFullName] = useState("");
  const [parentFullName, setParentFullName] = useState("");
  const [phoneNumber, setPhoneNumber] = useState("");
  const [baseMonthlyTuition, setBaseMonthlyTuition] = useState("1500");
  const [hasBusTransport, setHasBusTransport] = useState(false);
  const [transportFeeInput, setTransportFeeInput] = useState("1000");
  const [validationError, setValidationError] = useState<string | null>(null);

  useEffect(() => {
    if (!isOpen) return;
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setValidationError(null);
        onClose();
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [isOpen, onClose]);

  if (!isOpen) return null;

  function handleClose() {
    setValidationError(null);
    onClose();
  }

  function handleClassroomSelectChange(event: React.ChangeEvent<HTMLSelectElement>) {
    const newGrade = event.target.value;
    setSelectedGrade(newGrade);
    if (onClassChange) {
      onClassChange(newGrade);
    }
  }

  async function handleEnrollmentSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setValidationError(null);

    const parsedTuition = Number(baseMonthlyTuition);
    const parsedTransport = hasBusTransport ? Number(transportFeeInput) || 1000 : 0;

    if (!studentFullName.trim()) {
      setValidationError("Please enter the student's full name.");
      return;
    }
    if (!parentFullName.trim()) {
      setValidationError("Please enter the parent/guardian's name.");
      return;
    }
    if (!phoneNumber.trim()) {
      setValidationError("Please enter the parent's contact phone number.");
      return;
    }
    const phoneDigitCount = phoneNumber.replace(/\D/g, "").length;
    if (phoneDigitCount < 7 || phoneDigitCount > 15) {
      setValidationError("Please enter a valid phone number (7–15 digits).");
      return;
    }
    if (isNaN(parsedTuition) || parsedTuition <= 0) {
      setValidationError("Please enter a valid positive base tuition fee amount.");
      return;
    }

    await onAddStudent({
      studentName: studentFullName.trim(),
      parentName: parentFullName.trim(),
      phone: phoneNumber.trim(),
      grade: selectedGrade,
      tuitionFee: parsedTuition,
      hasTransport: hasBusTransport,
      transportFee: parsedTransport,
    });

    setStudentFullName("");
    setParentFullName("");
    setPhoneNumber("");
    setBaseMonthlyTuition("1500");
    setHasBusTransport(false);
    setTransportFeeInput("1000");
  }

  return (
    <div
      className="fixed inset-0 z-50 flex animate-overlay-fade-in items-center justify-center bg-black/30 p-4 backdrop-blur-[2px]"
      role="dialog"
      aria-modal="true"
      aria-labelledby="enroll-student-modal-title"
      onClick={handleClose}
    >
      <div
        className="thin-scrollbar max-h-[calc(100dvh-2rem)] w-full max-w-[600px] animate-modal-pop-in overflow-y-auto rounded-[16px] border border-[#e6e8ea] bg-white shadow-[0_20px_40px_-8px_rgba(0,0,0,0.16)]"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-start justify-between gap-3 border-b border-[#f0f0f0] px-5 py-4">
          <div>
            <h2
              id="enroll-student-modal-title"
              className="text-[16px] font-semibold tracking-[-0.015em] text-[#161618]"
            >
              Enroll new student &amp; guardian
            </h2>
            <p className="mt-0.5 text-xs text-[#707070]">
              Register a student into a classroom with guardian contact details and monthly fee
            </p>
          </div>
          <button
            type="button"
            className="grid size-8 shrink-0 cursor-pointer place-items-center rounded-[8px] text-[#525252] transition-colors hover:bg-black/[0.05] hover:text-[#161618] focus-visible:outline-[#161618]"
            onClick={handleClose}
            aria-label="Close enrollment modal"
          >
            <XIcon className="size-4" />
          </button>
        </div>

        <form onSubmit={handleEnrollmentSubmit}>
          <div className="flex flex-col gap-4 px-5 py-5">
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div className="flex flex-col gap-1.5 sm:col-span-2">
                <label htmlFor="enroll-class-select" className={labelClass}>
                  Classroom
                </label>
                <select
                  id="enroll-class-select"
                  className={`${inputClass} select-chevron-ink cursor-pointer appearance-none pr-9`}
                  value={selectedGrade}
                  onChange={handleClassroomSelectChange}
                  aria-label="Select Enrollment Classroom"
                >
                  {classGrade.map((grade) => (
                    <option key={grade} value={grade}>
                      Class {grade}
                    </option>
                  ))}
                </select>
              </div>

              <div className="flex flex-col gap-1.5">
                <label htmlFor="student-name-input" className={labelClass}>
                  Student name *
                </label>
                <input
                  id="student-name-input"
                  type="text"
                  className={inputClass}
                  placeholder="e.g. Zaid Farooq"
                  value={studentFullName}
                  onChange={(e) => {
                    setStudentFullName(e.target.value);
                    if (validationError) setValidationError(null);
                  }}
                />
              </div>

              <div className="flex flex-col gap-1.5">
                <label htmlFor="parent-name-input" className={labelClass}>
                  Parent name *
                </label>
                <input
                  id="parent-name-input"
                  type="text"
                  className={inputClass}
                  placeholder="e.g. Farooq Ahmad"
                  value={parentFullName}
                  onChange={(e) => {
                    setParentFullName(e.target.value);
                    if (validationError) setValidationError(null);
                  }}
                />
              </div>

              <div className="flex flex-col gap-1.5">
                <label htmlFor="phone-input" className={labelClass}>
                  Phone number *
                </label>
                <input
                  id="phone-input"
                  type="tel"
                  className={`${inputClass} tabular-nums`}
                  placeholder="e.g. 9876543210"
                  value={phoneNumber}
                  onChange={(e) => {
                    setPhoneNumber(e.target.value);
                    if (validationError) setValidationError(null);
                  }}
                />
              </div>

              <div className="flex flex-col gap-1.5">
                <label htmlFor="tuition-fee-input" className={labelClass}>
                  Base monthly tuition (₹)
                </label>
                <div className="relative flex items-center">
                  <span className="pointer-events-none absolute left-3 text-sm font-medium text-[#707070]">
                    ₹
                  </span>
                  <input
                    id="tuition-fee-input"
                    type="number"
                    className={`${inputClass} pl-7 tabular-nums`}
                    placeholder="Enter fee amount"
                    value={baseMonthlyTuition}
                    onChange={(e) => {
                      setBaseMonthlyTuition(e.target.value);
                      if (validationError) setValidationError(null);
                    }}
                    min="1"
                  />
                </div>
              </div>
            </div>

            <label className="flex h-10 cursor-pointer items-center gap-2.5 rounded-[8px] border border-[#e6e8ea] bg-[#fafafa] px-3 text-sm font-medium text-[#161618] transition-colors hover:bg-[#f4f4f5]">
              <input
                type="checkbox"
                className="size-4 cursor-pointer accent-[#167e4b]"
                checked={hasBusTransport}
                onChange={(e) => setHasBusTransport(e.target.checked)}
              />
              <BusIcon className="size-4 shrink-0 text-[#525252]" />
              <span>Add bus service</span>
            </label>

            {hasBusTransport && (
              <div className="flex flex-col gap-2 rounded-[10px] border border-[#e6e8ea] bg-[#fafafa] p-4">
                <label htmlFor="enroll-transport-fee" className={labelClass}>
                  Monthly transport fee (₹)
                </label>
                <div className="relative flex items-center">
                  <span className="pointer-events-none absolute left-3 text-sm font-medium text-[#707070]">
                    ₹
                  </span>
                  <input
                    id="enroll-transport-fee"
                    type="number"
                    className={`${inputClass} pl-7 tabular-nums`}
                    placeholder="e.g. 500, 1000, 1500"
                    value={transportFeeInput}
                    onChange={(e) => setTransportFeeInput(e.target.value)}
                    min="0"
                  />
                </div>
                <p className="text-xs leading-relaxed text-[#707070]">
                  Set custom fare according to student route or distance (e.g. 2km = ₹500, 10km = ₹1,000).
                </p>
              </div>
            )}

            {validationError && (
              <p
                className="rounded-[8px] border border-[#fbe3e3] bg-[#fbf2f0] px-3 py-2 text-xs font-medium text-[#b91c1c]"
                role="alert"
              >
                {validationError}
              </p>
            )}
          </div>

          <div className="flex flex-wrap items-center justify-end gap-2 border-t border-[#f0f0f0] bg-[#fafafa]/70 px-5 py-3.5">
            <button
              type="button"
              className="inline-flex h-9 cursor-pointer items-center justify-center rounded-[8px] border border-[#e6e8ea] bg-white px-4 text-sm font-medium text-[#161618] shadow-[0_1px_2px_rgba(0,0,0,0.05)] transition-colors hover:bg-[#fafafa] focus-visible:outline-[#161618]"
              onClick={handleClose}
            >
              Cancel
            </button>

            <button
              type="submit"
              className="inline-flex h-9 shrink-0 cursor-pointer items-center justify-center gap-1.5 whitespace-nowrap rounded-[8px] border border-[#167e4b] bg-[#167e4b] px-4 text-sm font-medium text-white shadow-[0_1px_2px_rgba(0,0,0,0.05)] transition-[background-color,box-shadow] duration-150 hover:border-[#12693e] hover:bg-[#12693e] hover:shadow-[0_6px_16px_-6px_rgba(22,126,75,0.45)] focus-visible:outline-[#167e4b] disabled:pointer-events-none disabled:opacity-50"
            >
              <PlusIcon className="size-4 shrink-0" />
              <span>Complete Enrollment</span>
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

export default AdminAddStudentForm;
