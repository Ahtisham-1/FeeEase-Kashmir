import { useState } from "react";
import type { Student, Parent, FeeObligation, Payment } from "../../types";
import { getStudentFinancialSummary } from "../../utils/feeCalculator";
import { formatRupees } from "../../utils/format";
import {
  EyeIcon,
  EyeOffIcon,
  EditIcon,
  TrashIcon,
  UserIcon,
  BusIcon,
  SearchIcon,
  CheckCircleIcon,
  PlusIcon,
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
  onOpenEnroll?: () => void;
}

const controlButtonClass =
  "inline-flex h-8 shrink-0 cursor-pointer items-center justify-center gap-1.5 whitespace-nowrap rounded-[8px] border border-[#e6e8ea] bg-white px-3 text-[13px] font-medium text-[#161618] shadow-[0_1px_2px_rgba(0,0,0,0.05)] transition-colors duration-150 hover:bg-[#fafafa] focus-visible:outline-[#161618] disabled:pointer-events-none disabled:opacity-45";

const selectClass =
  "select-chevron-ink h-8 cursor-pointer appearance-none rounded-[8px] border border-[#e6e8ea] bg-white pl-3 pr-8 text-[13px] font-medium text-[#161618] shadow-[0_1px_2px_rgba(0,0,0,0.05)] outline-none transition-[border-color,box-shadow] duration-150 hover:bg-[#fafafa] focus:border-[#161618] focus:ring-2 focus:ring-[#161618]/10";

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
  onOpenEnroll,
}: AdminClassRosterProps) {
  const [isStudentsListVisible, setIsStudentsListVisible] = useState(true);
  const [sortCriteria, setSortCriteria] = useState<SortCriteria>("name-asc");
  const [searchQuery, setSearchQuery] = useState("");
  const [currentPage, setCurrentPage] = useState<number>(1);
  const pageSize = 5;

  const classStudents = students.filter(
    (student) => student.gradeName === selectedGrade,
  );

  // Precompute each student's pending balance ONCE per render instead of
  // recomputing it inside the sort comparator and again for every row.
  const netBalanceById = new Map<string, number>(
    classStudents.map((student) => [
      student.id,
      getStudentFinancialSummary(student.id, feeObligations, payments).netBalance,
    ]),
  );

  const parentsById = new Map(parents.map((parent) => [parent.id, parent]));

  const classTotalPending = classStudents.reduce(
    (sum, student) => sum + (netBalanceById.get(student.id) ?? 0),
    0,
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
  const safePage = Math.min(currentPage, totalPages);
  const startIndex = (safePage - 1) * pageSize;
  const paginatedStudents = displayedStudents.slice(startIndex, startIndex + pageSize);

  return (
    <section
      className="w-full overflow-hidden rounded-[12px] border border-[#e6e8ea] bg-white shadow-[0_1px_2px_rgba(0,0,0,0.05)]"
      aria-label="Classroom Student Roster"
    >
      {/* Card Header + Controls */}
      <div className="flex flex-wrap items-start justify-between gap-3 px-5 py-4">
        <div className="min-w-0">
          <h2 className="text-[16px] font-semibold tracking-[-0.015em] text-[#161618]">
            Class {selectedGrade} roster
          </h2>
          <p className="mt-1 text-[13px] font-medium text-[#525252] tabular-nums">
            <span className="font-semibold text-[#161618]">{classStudents.length}</span> enrolled ·{" "}
            <span className="font-semibold text-[#525252]">Total pending</span>{" "}
            <span
              className={
                classTotalPending === 0
                  ? "font-semibold text-[#167e4b]"
                  : "font-semibold text-[#b4432a]"
              }
            >
              {formatRupees(classTotalPending)}
            </span>
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            className={selectClass}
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
            className={selectClass}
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
            className={controlButtonClass}
            onClick={() => setIsStudentsListVisible((prev) => !prev)}
          >
            {isStudentsListVisible ? (
              <>
                <EyeOffIcon className="size-3.5 shrink-0 text-[#525252]" />
                <span>Hide</span>
              </>
            ) : (
              <>
                <EyeIcon className="size-3.5 shrink-0 text-[#525252]" />
                <span>Show</span>
              </>
            )}
          </button>

          {onOpenEnroll && (
            <button
              type="button"
              className="inline-flex h-8 shrink-0 cursor-pointer items-center justify-center gap-1.5 whitespace-nowrap rounded-[8px] border border-[#167e4b] bg-[#167e4b] px-3 text-[13px] font-medium text-white shadow-[0_1px_2px_rgba(0,0,0,0.05)] transition-[background-color,box-shadow] duration-150 hover:border-[#12693e] hover:bg-[#12693e] hover:shadow-[0_6px_16px_-6px_rgba(22,126,75,0.45)] focus-visible:outline-[#167e4b]"
              onClick={onOpenEnroll}
            >
              <PlusIcon className="size-3.5 shrink-0" />
              <span>Add student</span>
            </button>
          )}
        </div>
      </div>

      {/* Search Bar */}
      {isStudentsListVisible && classStudents.length > 0 && (
        <div className="px-5 pb-4">
          <div className="relative flex w-full max-w-[420px] items-center">
            <SearchIcon className="pointer-events-none absolute left-3 size-4 text-[#707070]" />
            <input
              type="text"
              className="h-9 w-full rounded-[8px] border border-[#e6e8ea] bg-[#fafafa] pl-9 pr-9 text-sm text-[#161618] placeholder:text-[#707070] outline-none transition-[border-color,background-color,box-shadow] duration-150 focus:border-[#161618] focus:bg-white focus:ring-2 focus:ring-[#161618]/10"
              placeholder={`Search Class ${selectedGrade} by student, parent, or phone…`}
              value={searchQuery}
              onChange={(e) => {
                setCurrentPage(1);
                setSearchQuery(e.target.value);
              }}
            />
            {searchQuery && (
              <button
                type="button"
                className="absolute right-2 grid size-6 cursor-pointer place-items-center rounded-md text-[#707070] transition-colors hover:bg-black/[0.05] hover:text-[#161618] focus-visible:outline-[#161618]"
                onClick={() => {
                  setCurrentPage(1);
                  setSearchQuery("");
                }}
                aria-label="Clear search"
                title="Clear search"
              >
                <XIcon className="size-3.5" />
              </button>
            )}
          </div>
        </div>
      )}

      {/* States & Roster Table */}
      {!isStudentsListVisible ? (
        <div className="border-t border-[#f0f0f0] px-5 py-10 text-center">
          <p className="text-sm text-[#707070]">
            Student list is collapsed. Click{" "}
            <strong className="font-semibold text-[#161618]">Show</strong> to view Class {selectedGrade} cohort.
          </p>
        </div>
      ) : classStudents.length === 0 ? (
        <div className="border-t border-[#f0f0f0] px-5 py-10 text-center">
          <p className="text-sm font-medium text-[#161618]">
            No students enrolled in Class {selectedGrade} yet.
          </p>
          <p className="mt-1 text-xs text-[#707070]">
            Click <strong className="font-semibold text-[#161618]">Add student</strong> to register students.
          </p>
        </div>
      ) : displayedStudents.length === 0 ? (
        <div className="border-t border-[#f0f0f0] px-5 py-10 text-center">
          <p className="text-sm text-[#707070]">
            No students match &ldquo;{searchQuery}&rdquo; in Class {selectedGrade}.
          </p>
          <button
            type="button"
            className={`${controlButtonClass} mt-3`}
            onClick={() => {
              setCurrentPage(1);
              setSearchQuery("");
            }}
          >
            Clear Search Filter
          </button>
        </div>
      ) : (
        <div className="thin-scrollbar overflow-x-auto">
          <table className="w-full min-w-[640px] border-collapse text-left text-sm">
            <thead className="bg-[#fafafa]">
              <tr>
                <th className="h-10 whitespace-nowrap border-y border-[#f0f0f0] px-3 text-xs font-semibold text-[#525252] first:pl-5 last:pr-5 lg:px-4">
                  Student
                </th>
                <th className="h-10 whitespace-nowrap border-y border-[#f0f0f0] px-3 text-xs font-semibold text-[#525252] first:pl-5 last:pr-5 lg:px-4">
                  Guardian
                </th>
                <th className="h-10 whitespace-nowrap border-y border-[#f0f0f0] px-3 text-xs font-semibold text-[#525252] first:pl-5 last:pr-5 lg:px-4">
                  Service
                </th>
                <th className="h-10 whitespace-nowrap border-y border-[#f0f0f0] px-3 text-right text-xs font-semibold text-[#525252] first:pl-5 last:pr-5 lg:px-4">
                  Fee status
                </th>
                <th className="h-10 whitespace-nowrap border-y border-[#f0f0f0] px-3 text-right text-xs font-semibold text-[#525252] first:pl-5 last:pr-5 lg:px-4">
                  Actions
                </th>
              </tr>
            </thead>
            <tbody>
              {paginatedStudents.map((student) => {
                const guardian = parentsById.get(student.parentId);
                const netBalance = netBalanceById.get(student.id) ?? 0;

                return (
                  <tr
                    key={student.id}
                    className="h-14 border-b border-[#f0f0f0] transition-colors duration-150 last:border-b-0 hover:bg-[#fcfcfc]"
                  >
                    <td className="whitespace-nowrap px-3 py-2.5 first:pl-5 last:pr-5 lg:px-4">
                      <div className="flex items-center gap-2.5 lg:gap-3">
                        <span className="grid size-8 shrink-0 place-items-center rounded-full border border-[#e6e8ea] bg-[#f5f5f5] text-[#525252]">
                          <UserIcon className="size-4" />
                        </span>
                        <div className="min-w-0">
                          <p className="text-sm font-medium text-[#161618]">
                            {student.name}
                          </p>
                          <p className="font-mono text-[11.5px] text-[#707070]">
                            ID: {student.id} · Class {student.gradeName}
                          </p>
                        </div>
                      </div>
                    </td>

                    <td className="whitespace-nowrap px-3 py-2.5 first:pl-5 last:pr-5 lg:px-4">
                      <p className="text-sm text-[#161618]">
                        {guardian ? guardian.name : "N/A"}
                      </p>
                      {guardian?.phone && (
                        <p className="text-xs text-[#707070] tabular-nums">
                          {guardian.phone}
                        </p>
                      )}
                    </td>

                    <td className="whitespace-nowrap px-3 py-2.5 first:pl-5 last:pr-5 lg:px-4">
                      {student.hasTransport ? (
                        <span className="inline-flex flex-col items-start gap-0.5 whitespace-nowrap rounded-[10px] border border-[#fde68a] bg-[#fffbeb] px-2.5 py-1 text-xs font-medium leading-tight text-[#b45309] tabular-nums">
                          <span>Tuition</span>
                          <span className="inline-flex items-center gap-1">
                            <BusIcon className="size-3 shrink-0" />
                            <span>Bus +{formatRupees(student.transportFee ?? 1000)}</span>
                          </span>
                        </span>
                      ) : (
                        <span className="inline-flex items-center whitespace-nowrap rounded-full border border-[#bae6fd] bg-[#f0f9ff] px-2.5 py-0.5 text-xs font-medium text-[#0369a1]">
                          Tuition only
                        </span>
                      )}
                    </td>

                    <td className="whitespace-nowrap px-3 py-2.5 text-right first:pl-5 last:pr-5 lg:px-4">
                      {netBalance === 0 ? (
                        <span className="inline-flex items-center gap-1 whitespace-nowrap rounded-full border border-[#cfe9da] bg-[#f0faf4] px-2.5 py-0.5 text-xs font-medium text-[#167e4b]">
                          <CheckCircleIcon className="size-3.5 shrink-0" />
                          <span>Cleared</span>
                        </span>
                      ) : (
                        <span className="inline-flex items-center whitespace-nowrap rounded-full border border-[#f6d9cf] bg-[#fff7f3] px-2.5 py-0.5 text-xs font-medium text-[#b4432a] tabular-nums">
                          Pending {formatRupees(netBalance)}
                        </span>
                      )}
                    </td>

                    <td className="whitespace-nowrap px-3 py-2.5 text-right first:pl-5 last:pr-5 lg:px-4">
                      <div className="inline-flex items-center gap-1.5">
                        <button
                          type="button"
                          className="inline-flex h-8 cursor-pointer items-center justify-center gap-1 rounded-[8px] border border-[#e6e8ea] bg-white px-2.5 text-xs font-medium text-[#161618] shadow-[0_1px_2px_rgba(0,0,0,0.05)] transition-colors hover:bg-[#fafafa] focus-visible:outline-[#161618]"
                          onClick={() => onEditStudent?.(student)}
                          title="Edit Student Record"
                        >
                          <EditIcon className="size-3.5 shrink-0 text-[#525252]" />
                          <span>Edit</span>
                        </button>

                        <button
                          type="button"
                          className="inline-flex h-8 cursor-pointer items-center justify-center gap-1 rounded-[8px] border border-[#b91c1c] bg-[#b91c1c] px-2.5 text-xs font-medium text-white shadow-[0_1px_2px_rgba(0,0,0,0.05)] transition-colors hover:border-[#991b1b] hover:bg-[#991b1b] focus-visible:outline-[#b91c1c]"
                          onClick={() => onDeleteStudent?.(student.id)}
                          title="Delete Student"
                        >
                          <TrashIcon className="size-3.5 shrink-0" />
                          <span>Delete</span>
                        </button>
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      {/* Pagination Footer */}
      {isStudentsListVisible && displayedStudents.length > pageSize && (
        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[#f0f0f0] bg-[#fafafa]/70 px-5 py-3">
          <span className="text-xs text-[#707070] tabular-nums">
            Page <strong className="font-semibold text-[#161618]">{safePage}</strong> of{" "}
            <strong className="font-semibold text-[#161618]">{totalPages}</strong> ·{" "}
            {displayedStudents.length} students
          </span>

          <div className="flex items-center gap-2">
            <button
              type="button"
              className={controlButtonClass}
              disabled={safePage === 1}
              onClick={() => setCurrentPage((prev) => Math.max(1, Math.min(prev, totalPages) - 1))}
            >
              Previous
            </button>
            <button
              type="button"
              className={controlButtonClass}
              disabled={safePage >= totalPages}
              onClick={() => setCurrentPage((prev) => Math.min(totalPages, prev + 1))}
            >
              Next
            </button>
          </div>
        </div>
      )}
    </section>
  );
}

export default AdminClassRoster;
