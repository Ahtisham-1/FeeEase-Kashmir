import { useState } from "react";
import type { Student, Parent, FeeObligation, Payment } from "../../types";
import { getStudentFinancialSummary } from "../../utils/feeCalculator";
import { formatRupees } from "../../utils/format";
import {
  EyeIcon,
  EyeOffIcon,
  EditIcon,
  TrashIcon,
  UsersIcon,
  UserIcon,
  BusIcon,
  SearchIcon,
  CheckCircleIcon,
  XIcon,
} from "../common/Icons";

export type SortCriteria = "name-asc" | "name-desc" | "fees-high" | "fees-low";

export interface AdminClassRosterProps {
  students?: Student[];
  parents?: Parent[];
  feeObligations?: FeeObligation[];
  payments?: Payment[];
  selectedGrade?: string;
  classGrade?: string[];
  onSelectGrade?: (grade: string) => void;
  onEditStudent?: (student: Student) => void;
  onDeleteStudent?: (studentId: string) => void;
}

export function AdminClassRoster({
  students = [],
  parents = [],
  feeObligations = [],
  payments = [],
  selectedGrade = "1st",
  classGrade = [],
  onSelectGrade,
  onEditStudent,
  onDeleteStudent,
}: AdminClassRosterProps) {
  const [isStudentsListVisible, setIsStudentsListVisible] = useState(true);
  const [sortCriteria, setSortCriteria] = useState<SortCriteria>("name-asc");
  const [searchQuery, setSearchQuery] = useState("");
  const [currentPage, setCurrentPage] = useState<number>(1);
  const pageSize = 5;

  const classStudents = students.filter(
    (student) => student.gradeName === selectedGrade
  );

  // Precompute each student's pending balance ONCE per render instead of
  // recomputing it inside the sort comparator and again for every row.
  const netBalanceById = new Map<string, number>(
    classStudents.map((student) => [
      student.id,
      getStudentFinancialSummary(student.id, feeObligations, payments).netBalance,
    ])
  );

  const parentsById = new Map(parents.map((parent) => [parent.id, parent]));

  const classTotalPending = classStudents.reduce(
    (sum, student) => sum + (netBalanceById.get(student.id) ?? 0),
    0
  );

  const sortedStudents = [...classStudents].sort((studentA, studentB) => {
    if (sortCriteria === "name-asc") {
      return studentA.name.localeCompare(studentB.name);
    }
    if (sortCriteria === "name-desc") {
      return studentB.name.localeCompare(studentA.name);
    }

    const balanceA = netBalanceById.get(studentA.id) ?? 0;
    const balanceB = netBalanceById.get(studentB.id) ?? 0;

    if (sortCriteria === "fees-high") {
      return balanceB - balanceA;
    }
    return balanceA - balanceB;
  });

  const displayedStudents = sortedStudents.filter((student) => {
    if (!searchQuery.trim()) return true;
    const query = searchQuery.toLowerCase();
    const guardian = parentsById.get(student.parentId);
    return (
      student.name.toLowerCase().includes(query) ||
      (guardian !== undefined &&
        (guardian.name.toLowerCase().includes(query) ||
          guardian.phone.includes(query)))
    );
  });

  const totalPages = Math.ceil(displayedStudents.length / pageSize) || 1;
  const startIndex = (currentPage - 1) * pageSize;
  const paginatedStudents = displayedStudents.slice(startIndex, startIndex + pageSize);

  return (
    <div
      className="relative w-full animate-card-enter rounded-[20px] border border-card-border bg-card-bg p-7 shadow-card transition-all duration-[220ms] ease-[cubic-bezier(0.16,1,0.3,1)] hover:border-[#cbd5e1] hover:shadow-card-hover max-[600px]:rounded-[14px] max-[600px]:px-4 max-[600px]:py-5"
      role="region"
      aria-label="Classroom Student Roster"
    >
      {/* Header Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-card-border pb-[0.85rem] max-[600px]:flex-col max-[600px]:items-stretch">
        <div className="mb-0 flex flex-wrap items-center gap-2 text-[0.82rem] font-extrabold uppercase tracking-[0.05em] text-emerald-dark max-[480px]:text-[0.78rem]">
          <UsersIcon className="size-[18px] shrink-0 text-emerald-primary" />
          <span>CLASS {selectedGrade} ROSTER ({classStudents.length} ENROLLED)</span>
        </div>

        <div className="flex flex-wrap items-center gap-2 max-[600px]:w-full">
          <select
            className="select-chevron min-h-[38px] w-full max-w-[160px] cursor-pointer appearance-none rounded-[14px] border border-input-border bg-input-bg py-[0.45rem] pl-3 pr-10 font-sans text-[0.8rem] font-semibold text-text-primary outline-none transition-all duration-[160ms] ease-in-out focus:border-emerald-primary focus:bg-white focus:shadow-[0_0_0_3px_rgba(16,185,129,0.15)] max-[600px]:min-w-[130px] max-[600px]:flex-1"
            value={selectedGrade}
            onChange={(e) => {
              setCurrentPage(1);
              onSelectGrade?.(e.target.value);
            }}
            aria-label="Filter by Grade"
          >
            {classGrade.map((grade) => (
              <option value={grade} key={grade}>
                Class {grade}
              </option>
            ))}
          </select>

          <select
            className="select-chevron min-h-[38px] w-full max-w-[160px] cursor-pointer appearance-none rounded-[14px] border border-input-border bg-input-bg py-[0.45rem] pl-3 pr-10 font-sans text-[0.8rem] font-semibold text-text-primary outline-none transition-all duration-[160ms] ease-in-out focus:border-emerald-primary focus:bg-white focus:shadow-[0_0_0_3px_rgba(16,185,129,0.15)] max-[600px]:min-w-[130px] max-[600px]:flex-1"
            value={sortCriteria}
            onChange={(e) => setSortCriteria(e.target.value as SortCriteria)}
            aria-label="Sort Students"
          >
            <option value="name-asc">Sort: A to Z</option>
            <option value="name-desc">Sort: Z to A</option>
            <option value="fees-high">Sort: Fees (High to Low)</option>
            <option value="fees-low">Sort: Fees (Low to High)</option>
          </select>

          <button
            type="button"
            className={`inline-flex min-h-[38px] cursor-pointer items-center justify-center gap-[0.45rem] whitespace-nowrap rounded-full border px-[0.85rem] py-[0.45rem] font-sans text-[0.8rem] transition-all duration-[160ms] ease-in-out max-[600px]:min-w-[130px] max-[600px]:flex-1 ${
              isStudentsListVisible
                ? "border-input-border bg-emerald-gradient font-extrabold text-white shadow-emerald-glow"
                : "border-input-border bg-[#f1f5f9] font-bold text-text-primary shadow-none"
            }`}
            onClick={() => setIsStudentsListVisible((prev) => !prev)}
          >
            {isStudentsListVisible ? (
              <>
                <EyeOffIcon className="size-[18px] shrink-0" />
                <span>Hide</span>
              </>
            ) : (
              <>
                <EyeIcon className="size-[18px] shrink-0" />
                <span>Show</span>
              </>
            )}
          </button>
        </div>
      </div>

      {/* Class Cohort Quick Stats & Search Bar */}
      {isStudentsListVisible && classStudents.length > 0 && (
        <div className="mt-3 flex flex-col gap-2">
          <div className="flex items-center justify-between rounded-[8px] border border-card-border bg-input-bg px-3 py-[0.45rem] text-[0.8rem]">
            <span className="text-text-secondary">
              Cohort Total: <strong>{classStudents.length} Students</strong>
            </span>
            <span className="text-text-secondary">
              Total Pending:{" "}
              <strong className={classTotalPending === 0 ? "text-emerald-dark" : "text-amber-primary"}>
                {formatRupees(classTotalPending)}
              </strong>
            </span>
          </div>

          <div className="relative flex w-full items-center">
            <SearchIcon className="pointer-events-none absolute left-[0.85rem] text-text-muted" />
            <input
              type="text"
              className="h-9 min-h-[44px] w-full rounded-[8px] border border-input-border bg-input-bg py-3 pl-[2.35rem] pr-[2.4rem] font-sans text-[0.82rem] font-semibold text-text-primary outline-none transition-all duration-[160ms] ease-in-out focus:border-emerald-primary focus:bg-white focus:shadow-[0_0_0_3px_rgba(16,185,129,0.15)]"
              placeholder={`Search in Class ${selectedGrade} by student or parent name...`}
              value={searchQuery}
              onChange={(e) => {
                setCurrentPage(1);
                setSearchQuery(e.target.value);
              }}
            />
            {searchQuery && (
              <button
                type="button"
                className="absolute right-[0.55rem] top-1/2 flex size-[22px] -translate-y-1/2 cursor-pointer items-center justify-center rounded-full border-0 bg-transparent p-0 text-text-muted transition-all duration-[160ms] ease-in-out hover:bg-[#f1f5f9] hover:text-text-secondary"
                onClick={() => {
                  setCurrentPage(1);
                  setSearchQuery("");
                }}
                aria-label="Clear search"
                title="Clear search"
              >
                <XIcon className="size-[13px]" />
              </button>
            )}
          </div>
        </div>
      )}

      {!isStudentsListVisible ? (
        <div className="mt-[0.85rem] rounded-[14px] border border-dashed border-[#cbd5e1] bg-input-bg px-4 py-9 text-center">
          <p className="text-[0.76rem] text-text-secondary">
            Student list is collapsed. Click <strong>"Show"</strong> to view Class {selectedGrade} cohort.
          </p>
        </div>
      ) : classStudents.length === 0 ? (
        <div className="mt-[0.65rem] px-2 py-6 text-center text-[0.85rem] leading-[1.55] text-text-secondary">
          <p>No students enrolled in Class {selectedGrade} yet.</p>
          <p className="text-[0.76rem] text-text-secondary">Use the enrollment form on the left to register students.</p>
        </div>
      ) : displayedStudents.length === 0 ? (
        <div className="mt-[0.65rem] px-2 py-6 text-center text-[0.85rem] leading-[1.55] text-text-secondary">
          <p>No students match "{searchQuery}" in Class {selectedGrade}.</p>
          <button
            type="button"
            className="mt-[0.4rem] inline-flex min-h-[34px] cursor-pointer items-center justify-center gap-[0.45rem] whitespace-nowrap rounded-full border border-input-border bg-[#f1f5f9] px-[0.95rem] py-[0.45rem] font-sans text-[0.78rem] font-bold text-text-primary shadow-none transition-all duration-[160ms] ease-in-out hover:bg-[#e2e8f0]"
            onClick={() => {
              setCurrentPage(1);
              setSearchQuery("");
            }}
          >
            Clear Search Filter
          </button>
        </div>
      ) : (
        <div className="thin-scrollbar mt-[0.65rem] flex max-h-[240px] flex-col gap-[0.65rem] overflow-y-auto pr-1">
          {paginatedStudents.map((student) => {
            const guardian = parentsById.get(student.parentId);
            const netBalance = netBalanceById.get(student.id) ?? 0;

            return (
              <div
                key={student.id}
                className="flex items-center justify-between gap-[0.85rem] rounded-[14px] border border-card-border bg-white px-[1.15rem] py-[0.95rem] shadow-item transition-all duration-[160ms] ease-in-out hover:border-[#cbd5e1] hover:shadow-item-hover max-[640px]:flex-col max-[640px]:items-start max-[640px]:gap-3"
              >
                <div className="flex flex-col gap-[0.2rem]">
                  <strong className="flex flex-wrap items-center gap-[0.4rem] text-[0.9rem] font-bold text-text-primary">
                    <UserIcon className="size-[15px] shrink-0 text-emerald-dark" />
                    <span>{student.name}</span>
                  </strong>
                  <span className="text-[0.76rem] text-text-secondary">
                    Parent: {guardian ? guardian.name : "N/A"} ({guardian ? guardian.phone : ""})
                  </span>
                  <div className="mt-[0.2rem] flex items-center gap-[0.4rem]">
                    <span className="text-[0.72rem] font-extrabold text-emerald-dark">
                      Class {student.gradeName}
                    </span>
                    {student.hasTransport && (
                      <span className="inline-flex items-center gap-[3px] rounded-full border border-warning-border bg-amber-light px-[0.45rem] py-[0.15rem] text-[0.68rem] font-bold text-warning-text">
                        <BusIcon className="size-3" />
                        <span>Bus (+{formatRupees(student.transportFee ?? 1000)})</span>
                      </span>
                    )}
                  </div>
                </div>

                <div className="flex shrink-0 items-center gap-4 max-[640px]:w-full max-[640px]:justify-between">
                  <div className="flex flex-col items-end gap-[0.15rem] max-[640px]:items-start">
                    <span className="text-[0.72rem] font-bold text-text-muted">
                      ID: {student.id}
                    </span>
                    <div className="flex flex-col items-end gap-[0.15rem]">
                      {netBalance === 0 ? (
                        <span className="inline-flex items-center gap-[3px] whitespace-nowrap rounded-full border border-success-border bg-success-bg px-[0.45rem] py-[0.15rem] text-[0.72rem] font-extrabold uppercase tracking-[0.04em] text-success-text">
                          <CheckCircleIcon className="size-3" />
                          <span>Cleared</span>
                        </span>
                      ) : (
                        <>
                          <span className="text-[0.72rem] font-extrabold uppercase tracking-[0.05em] text-text-secondary">
                            PENDING:
                          </span>
                          <strong className="text-[0.95rem] font-extrabold text-amber-primary">
                            {formatRupees(netBalance)}
                          </strong>
                        </>
                      )}
                    </div>
                  </div>

                  <div className="flex items-center gap-[0.4rem]">
                    <button
                      type="button"
                      className="inline-flex min-h-[34px] cursor-pointer items-center justify-center gap-[0.45rem] whitespace-nowrap rounded-full border border-input-border bg-[#f1f5f9] px-3 py-[0.4rem] font-sans text-[0.76rem] font-bold text-text-primary shadow-none transition-all duration-[160ms] ease-in-out hover:bg-[#e2e8f0]"
                      onClick={() => onEditStudent?.(student)}
                      title="Edit Student Record"
                    >
                      <EditIcon className="size-[18px] shrink-0" />
                      <span>Edit</span>
                    </button>

                    <button
                      type="button"
                      className="inline-flex min-h-[34px] cursor-pointer items-center justify-center gap-[0.45rem] whitespace-nowrap rounded-full border border-danger-border bg-danger-bg px-3 py-[0.4rem] font-sans text-[0.76rem] font-bold text-danger-text shadow-none transition-all duration-[160ms] ease-in-out hover:bg-danger-text hover:text-white"
                      onClick={() => onDeleteStudent?.(student.id)}
                      title="Delete Student"
                    >
                      <TrashIcon className="size-[18px] shrink-0" />
                      <span>Delete</span>
                    </button>
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* Pagination Controls */}
      {isStudentsListVisible && displayedStudents.length > pageSize && (
        <div className="mt-4 flex items-center justify-between border-t border-card-border pt-3">
          <button
            type="button"
            className="inline-flex min-h-[34px] cursor-pointer items-center justify-center gap-[0.45rem] whitespace-nowrap rounded-full border border-input-border bg-[#f1f5f9] px-[0.95rem] py-[0.45rem] font-sans text-[0.78rem] font-bold text-text-primary shadow-none transition-all duration-[160ms] ease-in-out hover:bg-[#e2e8f0] disabled:cursor-not-allowed disabled:bg-[#cbd5e1] disabled:text-[#64748b] disabled:opacity-45"
            disabled={currentPage === 1}
            onClick={() => setCurrentPage((prev) => Math.max(1, prev - 1))}
          >
            ◀ Previous
          </button>

          <span className="text-[0.85rem] font-semibold text-text-secondary">
            Page {currentPage} of {totalPages} ({displayedStudents.length} Students)
          </span>

          <button
            type="button"
            className="inline-flex min-h-[34px] cursor-pointer items-center justify-center gap-[0.45rem] whitespace-nowrap rounded-full border border-input-border bg-[#f1f5f9] px-[0.95rem] py-[0.45rem] font-sans text-[0.78rem] font-bold text-text-primary shadow-none transition-all duration-[160ms] ease-in-out hover:bg-[#e2e8f0] disabled:cursor-not-allowed disabled:bg-[#cbd5e1] disabled:text-[#64748b] disabled:opacity-45"
            disabled={currentPage >= totalPages}
            onClick={() => setCurrentPage((prev) => Math.min(totalPages, prev + 1))}
          >
            Next ▶
          </button>
        </div>
      )}
    </div>
  );
}

export default AdminClassRoster;
