import { useState } from "react";
import type { Student, Parent } from "../../types";
import { useModalBehavior } from "../../hooks/useModalBehavior";
import { CheckIcon, XIcon, BusIcon } from "../common/Icons";

export interface AdminEditStudentModalProps {
  student: Student | null | undefined;
  parent: Parent | null | undefined;
  isOpen: boolean;
  onClose: () => void;
  onSave: (
    studentId: string,
    newStudentName: string,
    newParentName: string,
    newPhone: string,
    hasTransport?: boolean,
    transportFee?: number
  ) => void;
}

interface InnerFormProps {
  student: Student;
  parent: Parent | null | undefined;
  onClose: () => void;
  onSave: (
    studentId: string,
    newStudentName: string,
    newParentName: string,
    newPhone: string,
    hasTransport?: boolean,
    transportFee?: number
  ) => void;
}

const inputClass =
  "h-10 w-full rounded-[8px] border border-[#e6e8ea] bg-white px-3 text-sm font-normal text-[#161618] placeholder:text-[#707070] shadow-[0_1px_2px_rgba(0,0,0,0.03)] outline-none transition-[border-color,box-shadow] duration-150 focus:border-[#161618] focus:ring-2 focus:ring-[#161618]/10";

const labelClass = "text-xs font-medium text-[#525252]";

function AdminEditStudentForm({
  student,
  parent,
  onClose,
  onSave,
}: InnerFormProps) {
  const [studentName, setStudentName] = useState(student.name);
  const [parentName, setParentName] = useState(parent?.name || "");
  const [phone, setPhone] = useState(parent?.phone || "");
  const [hasTransport, setHasTransport] = useState<boolean>(Boolean(student.hasTransport));
  const [transportFeeInput, setTransportFeeInput] = useState<string>(
    String(student.transportFee ?? 1000)
  );

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    const parsedTransportFee = hasTransport ? Number(transportFeeInput) || 1000 : 0;
    onSave(
      student.id,
      studentName.trim(),
      parentName.trim(),
      phone.trim(),
      hasTransport,
      parsedTransportFee
    );
    onClose();
  }

  return (
    <>
      <div className="flex items-start justify-between gap-3 border-b border-[#f0f0f0] px-5 py-4">
        <div>
          <h3
            id="edit-modal-title"
            className="text-[16px] font-semibold tracking-[-0.015em] text-[#161618]"
          >
            Edit student &amp; transport settings
          </h3>
          <p className="mt-0.5 font-mono text-xs text-[#707070]">
            ID: {student.id} · Class {student.gradeName}
          </p>
        </div>
        <button
          type="button"
          className="grid size-8 shrink-0 cursor-pointer place-items-center rounded-[8px] text-[#525252] transition-colors hover:bg-black/[0.05] hover:text-[#161618] focus-visible:outline-[#161618]"
          onClick={onClose}
          aria-label="Close edit modal"
        >
          <XIcon className="size-4" />
        </button>
      </div>

      <form onSubmit={handleSubmit}>
        <div className="flex flex-col gap-4 px-5 py-5">
          <div className="flex flex-col gap-1.5">
            <label htmlFor="edit-student-name-input" className={labelClass}>
              Student full name
            </label>
            <input
              id="edit-student-name-input"
              type="text"
              className={inputClass}
              value={studentName}
              onChange={(e) => setStudentName(e.target.value)}
              required
            />
          </div>

          <div className="flex flex-col gap-1.5">
            <label htmlFor="edit-parent-name-input" className={labelClass}>
              Parent / guardian name
            </label>
            <input
              id="edit-parent-name-input"
              type="text"
              className={inputClass}
              value={parentName}
              onChange={(e) => setParentName(e.target.value)}
              required
            />
          </div>

          <div className="flex flex-col gap-1.5">
            <label htmlFor="edit-phone-input" className={labelClass}>
              Parent phone number
            </label>
            <input
              id="edit-phone-input"
              type="tel"
              className={`${inputClass} tabular-nums`}
              value={phone}
              onChange={(e) => setPhone(e.target.value)}
              required
            />
          </div>

          {/* Bus Service & Variable Transport Fee */}
          <label className="flex h-10 cursor-pointer items-center gap-2.5 rounded-[8px] border border-[#e6e8ea] bg-[#fafafa] px-3 text-sm font-medium text-[#161618] transition-colors hover:bg-[#f4f4f5]">
            <input
              type="checkbox"
              className="size-4 cursor-pointer accent-[#167e4b]"
              checked={hasTransport}
              onChange={(e) => setHasTransport(e.target.checked)}
            />
            <BusIcon className="size-4 shrink-0 text-[#525252]" />
            <span>Enrolled in bus service</span>
          </label>

          {hasTransport && (
            <div className="flex flex-col gap-2 rounded-[10px] border border-[#e6e8ea] bg-[#fafafa] p-4">
              <label htmlFor="edit-transport-fee-input" className={labelClass}>
                Monthly transport fee (₹)
              </label>
              <div className="relative flex items-center">
                <span className="pointer-events-none absolute left-3 text-sm font-medium text-[#707070]">
                  ₹
                </span>
                <input
                  id="edit-transport-fee-input"
                  type="number"
                  className={`${inputClass} pl-7 tabular-nums`}
                  placeholder="e.g. 500, 1000, 1500"
                  value={transportFeeInput}
                  onChange={(e) => setTransportFeeInput(e.target.value)}
                  min="0"
                  required
                />
              </div>
              <p className="text-xs leading-relaxed text-[#707070]">
                Variable rate: set according to student distance (e.g. 2km = ₹500, 10km = ₹1,000).
              </p>
            </div>
          )}
        </div>

        <div className="flex flex-wrap items-center justify-end gap-2 border-t border-[#f0f0f0] bg-[#fafafa]/70 px-5 py-3.5">
          <button
            type="button"
            className="inline-flex h-9 cursor-pointer items-center justify-center rounded-[8px] border border-[#e6e8ea] bg-white px-4 text-sm font-medium text-[#161618] shadow-[0_1px_2px_rgba(0,0,0,0.05)] transition-colors hover:bg-[#fafafa] focus-visible:outline-[#161618]"
            onClick={onClose}
          >
            Cancel
          </button>
          <button
            type="submit"
            className="inline-flex h-9 cursor-pointer items-center justify-center gap-1.5 rounded-[8px] border border-[#167e4b] bg-[#167e4b] px-4 text-sm font-medium text-white shadow-[0_1px_2px_rgba(0,0,0,0.05)] transition-[background-color,box-shadow] duration-150 hover:border-[#12693e] hover:bg-[#12693e] hover:shadow-[0_6px_16px_-6px_rgba(22,126,75,0.45)] focus-visible:outline-[#167e4b]"
          >
            <CheckIcon className="size-4 shrink-0" />
            <span>Save Profile &amp; Transport</span>
          </button>
        </div>
      </form>
    </>
  );
}

export function AdminEditStudentModal({
  student,
  parent,
  isOpen,
  onClose,
  onSave,
}: AdminEditStudentModalProps) {
  useModalBehavior(isOpen, onClose);

  if (!isOpen || !student) {
    return null;
  }

  return (
    <div
      className="fixed inset-0 z-50 flex animate-overlay-fade-in items-center justify-center bg-black/30 p-4 backdrop-blur-[2px]"
      onClick={onClose}
      role="dialog"
      aria-modal="true"
      aria-labelledby="edit-modal-title"
    >
      <div
        className="thin-scrollbar max-h-[calc(100dvh-2rem)] w-full max-w-[480px] animate-modal-pop-in overflow-y-auto rounded-[16px] border border-[#e6e8ea] bg-white shadow-[0_20px_40px_-8px_rgba(0,0,0,0.16)]"
        onClick={(e) => e.stopPropagation()}
      >
        <AdminEditStudentForm
          key={student.id}
          student={student}
          parent={parent}
          onClose={onClose}
          onSave={onSave}
        />
      </div>
    </div>
  );
}

export default AdminEditStudentModal;
