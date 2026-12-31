import { useState } from "react";
import type { NewStudentData } from "../../types";
import { PlusIcon, BusIcon } from "../common/Icons";

export interface AdminAddStudentFormProps {
  classGrade: string[];
  onAddStudent: (data: NewStudentData) => void;
  onClassChange?: (grade: string) => void;
}

export function AdminAddStudentForm({
  classGrade,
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

  function handleClassroomSelectChange(event: React.ChangeEvent<HTMLSelectElement>) {
    const newGrade = event.target.value;
    setSelectedGrade(newGrade);
    if (onClassChange) {
      onClassChange(newGrade);
    }
  }

  function handleEnrollmentSubmit(event: React.FormEvent<HTMLFormElement>) {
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

    onAddStudent({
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
      className="relative w-full animate-card-enter rounded-[20px] border border-card-border bg-card-bg p-7 shadow-card transition-all duration-[220ms] ease-[cubic-bezier(0.16,1,0.3,1)] hover:border-[#cbd5e1] hover:shadow-card-hover max-[600px]:rounded-[14px] max-[600px]:px-4 max-[600px]:py-5"
      role="region"
      aria-label="Student Enrollment Form"
    >
      <div className="mb-5 flex flex-wrap items-center justify-center gap-2 text-center text-[0.82rem] font-extrabold uppercase tracking-[0.05em] text-emerald-dark max-[480px]:mb-4 max-[480px]:text-[0.78rem]">
        <PlusIcon className="size-[18px] shrink-0 text-emerald-primary" />
        <span>ENROLL NEW STUDENT & GUARDIAN</span>
      </div>

      <form onSubmit={handleEnrollmentSubmit} className="flex flex-col gap-[0.4rem]">
        {/* Top Field: Select Class */}
        <div className="mb-3 flex w-full flex-col gap-[0.4rem]">
          <label
            htmlFor="enroll-class-select"
            className="text-[0.72rem] font-extrabold uppercase tracking-[0.05em] text-text-secondary"
          >
            SELECT CLASSROOM
          </label>
          <select
            id="enroll-class-select"
            className="select-chevron min-h-[44px] w-full cursor-pointer appearance-none rounded-[14px] border border-input-border bg-input-bg py-3 pl-4 pr-10 font-sans text-[16px] font-semibold text-text-primary outline-none transition-all duration-[160ms] ease-in-out focus:border-emerald-primary focus:bg-white focus:shadow-[0_0_0_3px_rgba(16,185,129,0.15)]"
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

        {/* Row 1: Student Name & Parent Name */}
        <div className="grid grid-cols-2 gap-[0.85rem] max-[768px]:grid-cols-1">
          <div className="flex w-full flex-col gap-[0.4rem]">
            <label
              htmlFor="student-name-input"
              className="text-[0.72rem] font-extrabold uppercase tracking-[0.05em] text-text-secondary"
            >
              STUDENT NAME *
            </label>
            <input
              id="student-name-input"
              type="text"
              className="min-h-[44px] w-full rounded-[14px] border border-input-border bg-input-bg px-4 py-3 font-sans text-[16px] font-semibold text-text-primary outline-none transition-all duration-[160ms] ease-in-out focus:border-emerald-primary focus:bg-white focus:shadow-[0_0_0_3px_rgba(16,185,129,0.15)]"
              placeholder="e.g. Zaid Farooq"
              value={studentFullName}
              onChange={(e) => {
                setStudentFullName(e.target.value);
                if (validationError) setValidationError(null);
              }}
            />
          </div>

          <div className="flex w-full flex-col gap-[0.4rem]">
            <label
              htmlFor="parent-name-input"
              className="text-[0.72rem] font-extrabold uppercase tracking-[0.05em] text-text-secondary"
            >
              PARENT NAME *
            </label>
            <input
              id="parent-name-input"
              type="text"
              className="min-h-[44px] w-full rounded-[14px] border border-input-border bg-input-bg px-4 py-3 font-sans text-[16px] font-semibold text-text-primary outline-none transition-all duration-[160ms] ease-in-out focus:border-emerald-primary focus:bg-white focus:shadow-[0_0_0_3px_rgba(16,185,129,0.15)]"
              placeholder="e.g. Farooq Ahmad"
              value={parentFullName}
              onChange={(e) => {
                setParentFullName(e.target.value);
                if (validationError) setValidationError(null);
              }}
            />
          </div>
        </div>

        {/* Row 2: Phone Number & Transport Toggle */}
        <div className="mt-[0.65rem] grid grid-cols-2 items-center gap-[0.85rem] max-[768px]:grid-cols-1">
          <div className="flex w-full flex-col gap-[0.4rem]">
            <label
              htmlFor="phone-input"
              className="text-[0.72rem] font-extrabold uppercase tracking-[0.05em] text-text-secondary"
            >
              PHONE NUMBER *
            </label>
            <input
              id="phone-input"
              type="tel"
              className="min-h-[44px] w-full rounded-[14px] border border-input-border bg-input-bg px-4 py-3 font-sans text-[16px] font-semibold text-text-primary outline-none transition-all duration-[160ms] ease-in-out focus:border-emerald-primary focus:bg-white focus:shadow-[0_0_0_3px_rgba(16,185,129,0.15)]"
              placeholder="e.g. 9876543210"
              value={phoneNumber}
              onChange={(e) => {
                setPhoneNumber(e.target.value);
                if (validationError) setValidationError(null);
              }}
            />
          </div>

          <div className="mt-4 flex w-full flex-col gap-[0.4rem] max-[768px]:mt-1">
            <label className="inline-flex cursor-pointer items-center gap-[0.55rem] text-[0.85rem] font-semibold text-text-primary">
              <input
                type="checkbox"
                checked={hasBusTransport}
                onChange={(e) => setHasBusTransport(e.target.checked)}
              />
              <span className="inline-flex cursor-pointer items-center gap-[0.35rem] text-[0.85rem] font-semibold">
                <BusIcon className="size-[15px] shrink-0 text-emerald-dark" />
                <span>Add Bus Service</span>
              </span>
            </label>
          </div>
        </div>

        {/* Conditional Transport Fee Input based on distance */}
        {hasBusTransport && (
          <div className="mt-[0.65rem] flex w-full flex-col gap-[0.4rem] rounded-[14px] border border-input-border bg-input-bg px-4 py-3">
            <label
              htmlFor="enroll-transport-fee"
              className="text-[0.72rem] font-extrabold uppercase tracking-[0.05em] text-text-secondary"
            >
              CUSTOM MONTHLY TRANSPORT FEE (₹) — ROUTE / DISTANCE PRICING
            </label>
            <div className="relative flex w-full items-center">
              <span className="pointer-events-none absolute left-4 text-[1rem] font-extrabold text-emerald-dark">
                ₹
              </span>
              <input
                id="enroll-transport-fee"
                type="number"
                className="min-h-[44px] w-full rounded-[14px] border border-input-border bg-input-bg py-3 pl-[2.2rem] pr-4 font-sans text-[16px] font-semibold text-text-primary outline-none transition-all duration-[160ms] ease-in-out focus:border-emerald-primary focus:bg-white focus:shadow-[0_0_0_3px_rgba(16,185,129,0.15)]"
                placeholder="e.g. 500, 1000, 1500"
                value={transportFeeInput}
                onChange={(e) => setTransportFeeInput(e.target.value)}
                min="0"
              />
            </div>
            <span className="text-[0.76rem] text-emerald-dark">
              💡 Set custom fare according to student distance (e.g. 2km = ₹500, 10km = ₹1,000).
            </span>
          </div>
        )}

        {/* Row 3: Base Monthly Fee & Submit Button */}
        <div className="mt-[0.65rem] grid grid-cols-2 items-center gap-[0.85rem] max-[768px]:grid-cols-1">
          <div className="flex w-full flex-col gap-[0.4rem]">
            <label
              htmlFor="tuition-fee-input"
              className="text-[0.72rem] font-extrabold uppercase tracking-[0.05em] text-text-secondary"
            >
              BASE MONTHLY TUITION (₹)
            </label>
            <div className="relative flex w-full items-center">
              <span className="pointer-events-none absolute left-4 text-[1rem] font-extrabold text-emerald-dark">
                ₹
              </span>
              <input
                id="tuition-fee-input"
                type="number"
                className="min-h-[44px] w-full rounded-[14px] border border-input-border bg-input-bg py-3 pl-[2.2rem] pr-4 font-sans text-[16px] font-semibold text-text-primary outline-none transition-all duration-[160ms] ease-in-out focus:border-emerald-primary focus:bg-white focus:shadow-[0_0_0_3px_rgba(16,185,129,0.15)]"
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

          <div className="mt-4 flex w-full flex-col gap-[0.4rem] max-[768px]:mt-1">
            <button
              type="submit"
              className="inline-flex min-h-[44px] w-full cursor-pointer items-center justify-center gap-2 rounded-[14px] border-0 bg-emerald-gradient px-[1.35rem] py-3 font-sans text-[0.9rem] font-extrabold text-white shadow-emerald-glow transition-all duration-[160ms] ease-in-out hover:-translate-y-px hover:shadow-emerald-glow-hover hover:brightness-105 active:translate-y-px active:brightness-[0.96] disabled:translate-y-0 disabled:cursor-not-allowed disabled:bg-[#cbd5e1] disabled:bg-none disabled:text-[#64748b] disabled:opacity-45 disabled:shadow-none"
            >
              <PlusIcon className="size-[18px] shrink-0" />
              <span>Complete Enrollment</span>
            </button>
          </div>
        </div>

        {validationError && (
          <div
            className="mt-[0.65rem] rounded-[8px] border border-danger-border bg-danger-bg px-4 py-[0.65rem] text-[0.82rem] font-semibold text-danger-text"
            role="alert"
          >
            {validationError}
          </div>
        )}
      </form>
    </div>
  );
}

export default AdminAddStudentForm;
