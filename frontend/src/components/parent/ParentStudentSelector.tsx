import type { Student } from "../../types";
import { UsersIcon, SchoolIcon } from "../common/Icons";

export interface ParentStudentSelectorProps {
  students: Student[];
  selectedStudentId: string;
  onSelectStudent: (studentId: string) => void;
  onConnectToSchool: () => void;
}

/**
 * WHAT: Student Selector for the Parent Portal.
 * WHY: A logged-in parent is already authenticated as themselves. They should never see or select
 * other parents from the school. If they have multiple children enrolled, they can switch between them here.
 * HOW: The backend (GET /api/students/) automatically filters students by current_user.parent_id.
 * This component simply displays the logged-in parent's enrolled child (or children) and allows switching.
 */
export function ParentStudentSelector({
  students,
  selectedStudentId,
  onSelectStudent,
  onConnectToSchool,
}: ParentStudentSelectorProps) {
  function handleStudentSelectChange(event: React.ChangeEvent<HTMLSelectElement>) {
    onSelectStudent(event.target.value);
  }

  if (students.length === 0) {
    return (
      <div
        className="relative flex min-h-[230px] w-full animate-card-enter flex-col items-center justify-center rounded-[20px] border border-card-border bg-card-bg px-6 py-10 shadow-card transition-all duration-[220ms] ease-[cubic-bezier(0.16,1,0.3,1)] hover:border-[#cbd5e1] hover:shadow-card-hover max-[960px]:min-h-0 max-[600px]:rounded-[14px]"
        role="region"
        aria-label="Family Account Selection"
      >
        <div className="mb-5 flex flex-wrap items-center justify-center gap-2 text-center text-[0.82rem] font-extrabold uppercase tracking-[0.05em] text-emerald-dark max-[480px]:mb-4 max-[480px]:text-[0.78rem]">
          STUDENT PORTAL
        </div>
        <div className="mb-[0.85rem] flex size-[50px] items-center justify-center rounded-full bg-emerald-light text-emerald-dark">
          <SchoolIcon className="size-6" />
        </div>
        <p className="mb-[0.2rem] text-center text-[0.92rem] text-text-primary">
          <strong>No Children Linked to This Account</strong>
        </p>
        <p className="text-center text-[0.76rem] text-text-secondary">
          Please contact the school office to link your parent account to your enrolled children.
        </p>
        <button
          type="button"
          className="mt-3 inline-flex min-h-[44px] cursor-pointer self-center items-center justify-center gap-2 rounded-[8px] border-0 bg-emerald-gradient px-[1.1rem] py-[0.7rem] font-sans text-[0.9rem] font-extrabold text-white shadow-emerald-glow transition-all duration-[160ms] ease-in-out hover:brightness-95"
          onClick={onConnectToSchool}
        >
          Connect to Your School
        </button>
      </div>
    );
  }

  const selectedStudent = students.find((s) => s.id === selectedStudentId) || students[0];

  return (
    <div
      className="relative flex min-h-[230px] w-full animate-card-enter flex-col justify-start rounded-[20px] border border-card-border bg-card-bg p-7 shadow-card transition-all duration-[220ms] ease-[cubic-bezier(0.16,1,0.3,1)] hover:border-[#cbd5e1] hover:shadow-card-hover max-[960px]:min-h-0 max-[600px]:rounded-[14px] max-[600px]:px-4 max-[600px]:py-5"
      role="region"
      aria-label="Family Account Selection"
    >
      <div className="mb-5 flex flex-wrap items-center justify-center gap-2 text-center text-[0.82rem] font-extrabold uppercase tracking-[0.05em] text-emerald-dark max-[480px]:mb-4 max-[480px]:text-[0.78rem]">
        <UsersIcon className="size-[18px] shrink-0 text-emerald-primary" />
        <span>MY ENROLLED CHILDREN</span>
      </div>

      <div className="flex flex-col gap-4">
        {students.length > 1 ? (
          /* Multi-child family: show selector */
          <div className="flex flex-col gap-[0.35rem]">
            <label
              htmlFor="student-select"
              className="text-[0.72rem] font-extrabold uppercase tracking-[0.05em] text-text-secondary"
            >
              Select Child to View & Pay Fees
            </label>
            <div>
              <select
                id="student-select"
                className="select-chevron min-h-[44px] w-full cursor-pointer appearance-none rounded-[14px] border border-input-border bg-input-bg py-3 pl-4 pr-10 font-sans text-[16px] font-semibold text-text-primary outline-none transition-all duration-[160ms] ease-in-out focus:border-emerald-primary focus:bg-white focus:shadow-[0_0_0_3px_rgba(16,185,129,0.15)]"
                value={selectedStudentId}
                onChange={handleStudentSelectChange}
                aria-label="Select Enrolled Student"
              >
                {students.map((child) => (
                  <option key={child.id} value={child.id}>
                    {child.name} — Class {child.gradeName}
                  </option>
                ))}
              </select>
            </div>
          </div>
        ) : (
          /* Single-child family: clean summary display */
          <div className="flex flex-col gap-[0.35rem]">
            <div className="flex flex-row items-start justify-between gap-4 py-[0.55rem]">
              <div>
                <span className="text-[0.72rem] font-extrabold uppercase tracking-[0.05em] text-text-secondary">
                  STUDENT
                </span>
                <div className="text-[1.35rem] font-black tracking-[0.02em] text-text-primary">
                  {selectedStudent.name.toUpperCase()}
                </div>
              </div>
              <div className="text-right">
                <span className="text-[0.72rem] font-extrabold uppercase tracking-[0.05em] text-text-secondary">
                  CLASS
                </span>
                <div className="text-[1.15rem] font-black text-emerald-primary">
                  Class {selectedStudent.gradeName}
                </div>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

export default ParentStudentSelector;
