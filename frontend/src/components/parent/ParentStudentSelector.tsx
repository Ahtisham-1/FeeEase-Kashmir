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
      <section
        className="flex w-full flex-col items-center justify-center rounded-[12px] border border-[#e6e8ea] bg-white px-6 py-10 text-center shadow-[0_1px_2px_rgba(0,0,0,0.05)]"
        role="region"
        aria-label="Family Account Selection"
      >
        <span className="mb-4 grid size-11 place-items-center rounded-full border border-[#e6e8ea] bg-[#fafafa] text-[#525252]">
          <SchoolIcon className="size-5" />
        </span>
        <h2 className="text-[16px] font-semibold tracking-[-0.015em] text-[#161618]">
          No Children Linked to This Account
        </h2>
        <p className="mt-1.5 max-w-[38ch] text-sm text-[#707070]">
          Please contact the school office to link your parent account to your enrolled children.
        </p>
        <button
          type="button"
          className="mt-5 inline-flex h-9 cursor-pointer items-center justify-center rounded-[8px] border border-[#167e4b] bg-[#167e4b] px-4 text-[13.5px] font-medium text-white shadow-[0_1px_2px_rgba(0,0,0,0.05)] transition-colors duration-150 hover:border-[#12693e] hover:bg-[#12693e] focus-visible:outline-[#167e4b]"
          onClick={onConnectToSchool}
        >
          Connect to Your School
        </button>
      </section>
    );
  }

  const selectedStudent = students.find((s) => s.id === selectedStudentId) || students[0];

  return (
    <section
      className="w-full overflow-hidden rounded-[12px] border border-[#e6e8ea] bg-white shadow-[0_1px_2px_rgba(0,0,0,0.05)]"
      role="region"
      aria-label="Family Account Selection"
    >
      <div className="flex items-center gap-2 border-b border-[#f0f0f0] px-5 py-3.5">
        <UsersIcon className="size-4 shrink-0 text-[#525252]" />
        <h2 className="text-[15px] font-semibold tracking-[-0.015em] text-[#161618]">
          My Enrolled Children
        </h2>
      </div>

      <div className="px-5 py-4">
        {students.length > 1 && (
          <div className="mb-4 flex flex-col gap-1.5 border-b border-[#f0f0f0] pb-4">
            <label
              htmlFor="student-select"
              className="text-xs font-medium text-[#525252]"
            >
              Select Child to View & Pay Fees
            </label>
            <select
              id="student-select"
              className="select-chevron-ink h-10 w-full cursor-pointer appearance-none rounded-[8px] border border-[#e6e8ea] bg-white pl-3 pr-9 text-sm font-medium text-[#161618] shadow-[0_1px_2px_rgba(0,0,0,0.03)] outline-none transition-[border-color,box-shadow] duration-150 focus:border-[#161618] focus:ring-2 focus:ring-[#161618]/10"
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
        )}

        <div className="flex items-center justify-between gap-4">
          <div className="min-w-0">
            <p className="text-xs font-medium text-[#707070]">Student</p>
            <p className="mt-0.5 truncate text-[18px] font-semibold leading-snug tracking-[-0.015em] text-[#161618]">
              {selectedStudent.name}
            </p>
          </div>
          <div className="shrink-0 text-right">
            <p className="text-xs font-medium text-[#707070]">Class</p>
            <span className="mt-1 inline-flex items-center rounded-full border border-[#e6e8ea] bg-[#fafafa] px-2.5 py-0.5 text-xs font-medium text-[#525252]">
              Class {selectedStudent.gradeName}
            </span>
          </div>
        </div>
      </div>
    </section>
  );
}

export default ParentStudentSelector;
