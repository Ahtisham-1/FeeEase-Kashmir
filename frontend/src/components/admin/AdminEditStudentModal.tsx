import { useState } from "react";
import type { Student, Parent } from "../../types";
import { useModalBehavior } from "../../hooks/useModalBehavior";
import { EditIcon, CheckIcon, XIcon, BusIcon } from "../common/Icons";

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
      <div className="mb-[1.15rem]">
        <h3
          id="edit-modal-title"
          className="flex items-center gap-2 text-[1.1rem] font-extrabold tracking-[-0.02em] text-text-primary"
        >
          <EditIcon className="size-[18px] shrink-0 text-emerald-primary" />
          <span>EDIT STUDENT & TRANSPORT SETTINGS</span>
        </h3>
        <span className="mt-1 block text-[0.76rem] text-text-secondary">
          ID: {student.id} • Class {student.gradeName}
        </span>
      </div>

      <form onSubmit={handleSubmit} className="flex flex-col gap-4">
        <div className="flex w-full flex-col gap-[0.4rem]">
          <label className="text-[0.72rem] font-extrabold uppercase tracking-[0.05em] text-text-secondary">
            Student Full Name
          </label>
          <input
            type="text"
            className="min-h-[44px] w-full rounded-[14px] border border-input-border bg-input-bg px-4 py-3 font-sans text-[16px] font-semibold text-text-primary outline-none transition-all duration-[160ms] ease-in-out focus:border-emerald-primary focus:bg-white focus:shadow-[0_0_0_3px_rgba(16,185,129,0.15)]"
            value={studentName}
            onChange={(e) => setStudentName(e.target.value)}
            required
          />
        </div>

        <div className="flex w-full flex-col gap-[0.4rem]">
          <label className="text-[0.72rem] font-extrabold uppercase tracking-[0.05em] text-text-secondary">
            Parent / Guardian Name
          </label>
          <input
            type="text"
            className="min-h-[44px] w-full rounded-[14px] border border-input-border bg-input-bg px-4 py-3 font-sans text-[16px] font-semibold text-text-primary outline-none transition-all duration-[160ms] ease-in-out focus:border-emerald-primary focus:bg-white focus:shadow-[0_0_0_3px_rgba(16,185,129,0.15)]"
            value={parentName}
            onChange={(e) => setParentName(e.target.value)}
            required
          />
        </div>

        <div className="flex w-full flex-col gap-[0.4rem]">
          <label className="text-[0.72rem] font-extrabold uppercase tracking-[0.05em] text-text-secondary">
            Parent Phone Number
          </label>
          <input
            type="tel"
            className="min-h-[44px] w-full rounded-[14px] border border-input-border bg-input-bg px-4 py-3 font-sans text-[16px] font-semibold text-text-primary outline-none transition-all duration-[160ms] ease-in-out focus:border-emerald-primary focus:bg-white focus:shadow-[0_0_0_3px_rgba(16,185,129,0.15)]"
            value={phone}
            onChange={(e) => setPhone(e.target.value)}
            required
          />
        </div>

        {/* Bus Service & Variable Transport Fee */}
        <div className="flex flex-col gap-3 rounded-[14px] border border-input-border bg-input-bg px-4 py-[0.85rem]">
          <label className="inline-flex cursor-pointer items-center gap-[0.55rem] text-[0.85rem] font-semibold text-text-primary">
            <input
              type="checkbox"
              className="size-[18px] cursor-pointer accent-emerald-primary"
              checked={hasTransport}
              onChange={(e) => setHasTransport(e.target.checked)}
            />
            <span className="inline-flex items-center gap-[0.35rem]">
              <BusIcon className="size-4 text-emerald-dark" />
              <strong>Enrolled in Bus Service</strong>
            </span>
          </label>

          {hasTransport && (
            <div className="mt-1 flex w-full flex-col gap-[0.4rem]">
              <label
                htmlFor="edit-transport-fee-input"
                className="text-[0.72rem] font-extrabold uppercase tracking-[0.05em] text-text-secondary"
              >
                MONTHLY TRANSPORT FEE (₹) — BASED ON DISTANCE / ROUTE
              </label>
              <div className="relative flex w-full items-center">
                <span className="pointer-events-none absolute left-4 text-[1rem] font-extrabold text-emerald-dark">
                  ₹
                </span>
                <input
                  id="edit-transport-fee-input"
                  type="number"
                  className="min-h-[44px] w-full rounded-[14px] border border-input-border bg-input-bg py-3 pl-[2.2rem] pr-4 font-sans text-[16px] font-semibold text-text-primary outline-none transition-all duration-[160ms] ease-in-out focus:border-emerald-primary focus:bg-white focus:shadow-[0_0_0_3px_rgba(16,185,129,0.15)]"
                  placeholder="e.g. 500, 1000, 1500"
                  value={transportFeeInput}
                  onChange={(e) => setTransportFeeInput(e.target.value)}
                  min="0"
                  required
                />
              </div>
              <span className="text-[0.76rem] text-emerald-dark">
                💡 Variable rate: Set according to student distance (e.g. 2km = ₹500, 10km = ₹1,000).
              </span>
            </div>
          )}
        </div>

        <div className="mt-5 flex gap-3 max-[440px]:flex-col-reverse">
          <button
            type="button"
            className="inline-flex min-h-[44px] cursor-pointer items-center justify-center gap-[0.45rem] whitespace-nowrap rounded-full border-0 bg-[#f1f5f9] px-[1.15rem] py-2 font-sans text-[0.82rem] font-bold text-text-primary shadow-none transition-all duration-[160ms] ease-in-out hover:bg-[#e2e8f0] max-[440px]:w-full"
            onClick={onClose}
          >
            <XIcon className="size-[18px] shrink-0" />
            <span>Cancel</span>
          </button>
          <button
            type="submit"
            className="inline-flex min-h-[44px] cursor-pointer items-center justify-center gap-2 rounded-[14px] border-0 bg-emerald-gradient px-[1.35rem] py-3 font-sans text-[0.9rem] font-extrabold text-white shadow-emerald-glow transition-all duration-[160ms] ease-in-out hover:-translate-y-px hover:shadow-emerald-glow-hover hover:brightness-105 active:translate-y-px active:brightness-[0.96] max-[440px]:w-full"
          >
            <CheckIcon className="size-[18px] shrink-0" />
            <span>Save Profile & Transport</span>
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
      className="fixed inset-0 z-[1000] flex animate-overlay-fade-in items-center justify-center bg-slate-900/45 p-4 backdrop-blur-[8px]"
      onClick={onClose}
      role="dialog"
      aria-modal="true"
      aria-labelledby="edit-modal-title"
    >
      <div
        className="thin-scrollbar max-h-[90vh] w-full max-w-[480px] animate-modal-pop-in overflow-y-auto rounded-[20px] border border-input-border bg-white p-[1.85rem] shadow-modal max-[480px]:rounded-[14px] max-[480px]:px-4 max-[480px]:py-5"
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
