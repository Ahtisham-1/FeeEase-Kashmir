import { useState, useEffect } from "react";

// ---> AUTH IMPORTS <---
import { useAuth } from "./hooks/useAuth";
import { LoginPage } from "./pages/LoginPage";
import { ApiError } from "./services/apiClient";
// ----------------------
import type {
  Role,
  AdminTab,
  Student,
  Parent,
  FeeObligation,
  Payment,
  NewStudentData,
} from "./types";
import {
  initialParents,
  initialFeeObligations,
  gradeArray,
  months,
} from "./data/mockData";
import { getStudentFinancialSummary } from "./utils/feeCalculator";

// Universal Components
import Header from "./components/common/Header";
import {
  TrendingUpIcon,
  UsersIcon,
  CalendarIcon,
  ArrowRightIcon,
  SchoolIcon,
  WalletIcon,
  ReceiptIcon,
  ShieldIcon,
  MenuIcon,
  XIcon,
} from "./components/common/Icons";

// Parent Portal Suite
import ParentStudentSelector from "./components/parent/ParentStudentSelector";
import FeeDetail from "./components/parent/FeeDetail";
import PayFeesForm from "./components/parent/PayFeesForm";
import PaymentHistory from "./components/parent/PaymentHistory";
import ConnectToSchool from "./components/parent/ConnectToSchool";

// Admin Portal Suite
import AdminCollectionsSummary from "./components/admin/AdminCollectionsSummary";
import AdminClassRoster from "./components/admin/AdminClassRoster";
import AdminAssignFeesForm from "./components/admin/AdminAssignFeesForm";
import AdminPromoteClass from "./components/admin/AdminPromoteClass";
import AdminPaymentHistory from "./components/admin/AdminPaymentHistory";
import AdminAddStudentForm from "./components/admin/AdminAddStudentForm";
import AdminEditStudentModal from "./components/admin/AdminEditStudentModal";

//Services import
import {
  createStudents,
  getStudents,
  deleteStudents,
  updateStudents,
} from "./services/studentApi";
import { createParent, getParents, updateParent } from "./services/parentApi";
import { getFees, assignBulkFees, deleteFee } from "./services/feeApi";
import { getPayments, sendPayment } from "./services/paymentApi";
/**
 * ============================================================================
 * FeeEase Central Application Orchestrator (App.tsx)
 * ============================================================================
 *
 * Architectural Purpose:
 * Serves as the central state store, in-memory domain database, and top-level
 * orchestrator connecting all Parent and Admin components.
 */
export function App() {
  // ---> AUTH BRIDGE HOOK <---
  /**
   * WHAT: We use our custom hook to check if the user has a valid token and get their real role!
   * WHY: This is the "bouncer" for the entire visual app. If they don't have a token, we don't show the dashboard.
   */
  const { isLoggedIn, userRole, authNotice, login, logout } = useAuth();

  // --------------------------------------------------------------------------
  // GLOBAL APPLICATION NAVIGATION STATE
  // Instead of a fake manual toggle switch, we lock the UI to their TRUE role!
  // --------------------------------------------------------------------------
  const activeUserRole = userRole as Role;

  // --------------------------------------------------------------------------
  // ADMIN SUB-NAVIGATION TAB STATE
  // Tabs: overview | students | fees | promotion
  // --------------------------------------------------------------------------
  const [activeAdminTab, setActiveAdminTab] = useState<AdminTab>("overview");
  const [isAdminMenuOpen, setIsAdminMenuOpen] = useState<boolean>(false);

  // WHAT: Stores the parent dashboard section currently visible.
  // WHY: Parents can focus on one task at a time instead of scrolling through every card.
  const [activeParentTab, setActiveParentTab] = useState<
    "home" | "connect" | "payment" | "history"
  >("home");

  // --------------------------------------------------------------------------
  // CENTRAL IN-MEMORY DOMAIN DATABASES (Clean Slate / Zero Mock Data)
  // Shared across ALL components in the school system
  // --------------------------------------------------------------------------
  const [parentsDatabase, setParentsDatabase] =
    useState<Parent[]>(initialParents);
  const [studentsDatabase, setStudentsDatabase] = useState<Student[]>([]);
  const [feeObligationsDatabase, setFeeObligationsDatabase] = useState<
    FeeObligation[]
  >(initialFeeObligations);
  const [paymentsDatabase, setPaymentsDatabase] = useState<Payment[]>([]);

  // --------------------------------------------------------------------------
  // SCHOOL DATA LOADING STATE (first backend fetch)
  // --------------------------------------------------------------------------
  const [isLoadingSchoolData, setIsLoadingSchoolData] = useState<boolean>(true);
  const [dataLoadError, setDataLoadError] = useState<string | null>(null);

  // --------------------------------------------------------------------------
  // PARENT PORTAL ACTIVE CONTEXT SELECTION STATE
  // Connected to: FeeDetail.tsx, PayFeesForm.tsx, PaymentHistory.tsx
  // --------------------------------------------------------------------------
  const [selectedStudentProfileId, setSelectedStudentProfileId] =
    useState<string>("");

  // --------------------------------------------------------------------------
  // ADMIN PORTAL FILTER & ASSIGNMENT STATE
  // Connected to: SelectClassComponent.tsx, AdminClassRoster.tsx, AdminAssignFeesForm.tsx, AdminPromoteClass.tsx
  // --------------------------------------------------------------------------
  const [selectedGradeForFilter, setSelectedGradeForFilter] = useState<string>(
    gradeArray[0],
  );
  const [standardTuitionFeeInput, setStandardTuitionFeeInput] =
    useState<number>(1500);

  // --------------------------------------------------------------------------
  // ADMIN EDIT STUDENT MODAL STATE
  // Connected to: AdminClassRoster.tsx (Triggers open) & AdminEditStudentModal.tsx (Renders form)
  // --------------------------------------------------------------------------
  const [studentTargetForEdit, setStudentTargetForEdit] =
    useState<Student | null>(null);
  const [isEditStudentRecordModalOpen, setIsEditStudentRecordModalOpen] =
    useState<boolean>(false);
  const [isAddStudentModalOpen, setIsAddStudentModalOpen] =
    useState<boolean>(false);

  useEffect(() => {
    if (!isLoggedIn) {
      setParentsDatabase(initialParents);
      setStudentsDatabase([]);
      setFeeObligationsDatabase(initialFeeObligations);
      setPaymentsDatabase([]);
      setSelectedStudentProfileId("");
      setDataLoadError(null);
      setIsLoadingSchoolData(true);
      setStudentTargetForEdit(null);
      setIsEditStudentRecordModalOpen(false);
      setIsAddStudentModalOpen(false);
      setActiveAdminTab("overview");
      setIsAdminMenuOpen(false);
      setActiveParentTab("home");
      return;
    }

    let cancelled = false;

    const loadDatabase = async () => {
      // Clear any old errors when we try to fetch
      setDataLoadError(null);
      setIsLoadingSchoolData(true);

      try {
        if (activeUserRole === "admin") {
          // Admin needs all school data to manage roster, fees, and collections
          const [parentsData, studentsData, feesData, paymentsData] =
            await Promise.all([
              getParents(),
              getStudents(),
              getFees(),
              getPayments(),
            ]);
          if (cancelled) return;

          setParentsDatabase(parentsData);
          setStudentsDatabase(studentsData);
          setFeeObligationsDatabase(feesData);
          setPaymentsDatabase(paymentsData);

          if (parentsData.length > 0) {
            const firstChild = studentsData.find(
              (student) => student.parentId === parentsData[0].id,
            );
            setSelectedStudentProfileId(firstChild ? firstChild.id : "");
          }
        } else {
          // Parent Role: Backend restricts GET /api/parents to admin only (require_admin).
          // We only fetch students, fees, and payments (which FastAPI filters by current_user.parent_id).
          const [studentsData, feesData, paymentsData] = await Promise.all([
            getStudents(),
            getFees(),
            getPayments(),
          ]);
          if (cancelled) return;

          setStudentsDatabase(studentsData);
          setFeeObligationsDatabase(feesData);
          setPaymentsDatabase(paymentsData);

          // Auto-select the first enrolled child for this parent
          if (studentsData.length > 0) {
            setSelectedStudentProfileId(studentsData[0].id);
          }
        }
      } catch (error) {
        if (!cancelled) {
          setDataLoadError(
            error instanceof Error
              ? error.message
              : "Failed to load school records.",
          );
        }
      } finally {
        if (!cancelled) setIsLoadingSchoolData(false);
      }
    };

    loadDatabase();
    return () => {
      cancelled = true;
    };
  }, [isLoggedIn, activeUserRole]);

  // ==========================================================================
  // COMPONENT-SPECIFIC BUSINESS MUTATION HANDLERS
  // ==========================================================================

  /**
   * LOGIC FOR: PayFeesForm.tsx (Parent Portal)
   * Throws with a user-readable message so the form can surface the exact
   * failure inside its confirmation modal instead of failing silently.
   */
  async function handleProcessPayment(
    paymentAmount: number,
    idempotencyKey?: string,
  ) {
    if (!selectedStudentProfileId) {
      throw new Error("No student is selected for this payment.");
    }
    if (paymentAmount <= 0) {
      throw new Error("Please enter a valid positive payment amount.");
    }

    const studentFees = feeObligationsDatabase.filter(
      (f) => f.studentId === selectedStudentProfileId,
    );
    const pendingFee =
      studentFees.find((f) => f.feeStatus === "partially_paid") ??
      studentFees.find((f) => f.feeStatus === "pending");
    if (!pendingFee) {
      throw new Error(
        "No pending fee record is available to attach this payment to.",
      );
    }

    await sendPayment(
      {
        amount: paymentAmount,
        fee_id: Number(pendingFee.id),
        student_id: Number(selectedStudentProfileId),
        date_time: new Date().toISOString(),
        status: "SUCCESS",
      },
      idempotencyKey,
    );

    // Refresh fees + payments so the ledger reflects the server's truth.
    const [feesData, paymentsData] = await Promise.all([
      getFees(),
      getPayments(),
    ]);
    setFeeObligationsDatabase(feesData);
    setPaymentsDatabase(paymentsData);
  }

  /**
   * LOGIC FOR: AdminAddStudentForm.tsx (Admin Tab: students)
   */
  async function handleEnrollStudentAccount(enrollmentData: NewStudentData) {
    try {
      const savedParent = await createParent({
        name: enrollmentData.parentName,
        phone: enrollmentData.phone,
      });

      const savedStudent = await createStudents({
        ...enrollmentData,
        parentId: Number(savedParent.id),
      });

      const [parentsFromDb, studentsFromDb] = await Promise.all([
        getParents(),
        getStudents(),
      ]);

      setParentsDatabase(parentsFromDb);
      setStudentsDatabase(studentsFromDb);

      if (savedStudent?.id != null) {
        setSelectedStudentProfileId(String(savedStudent.id));
      }

      alert(
        `Successfully enrolled student ${enrollmentData.studentName} into Class ${enrollmentData.grade}!`,
      );
    } catch (error) {
      alert(
        error instanceof Error
          ? error.message
          : "Error enrolling student. Check backend connection",
      );
    }
  }

  /**
   * LOGIC FOR: AdminClassRoster.tsx (Admin Tab: students)
   */
  function handleInitiateStudentEdit(targetStudent: Student) {
    setStudentTargetForEdit(targetStudent);
    setIsEditStudentRecordModalOpen(true);
  }

  /**
   * LOGIC FOR: AdminClassRoster.tsx (Delete Student Action)
   * Fee obligations are removed first: the server's student DELETE does not
   * cascade, and leftover fee rows referencing the student would fail the delete.
   */
  async function handleDeleteStudent(studentId: string) {
    const studentToDelete = studentsDatabase.find((s) => s.id === studentId);
    if (!studentToDelete) return;

    const isConfirmed = window.confirm(
      `Are you sure you want to remove ${studentToDelete.name} from Class ${studentToDelete.gradeName}? This will also delete their associated fee records.`,
    );
    if (!isConfirmed) return;

    try {
      const studentFees = feeObligationsDatabase.filter(
        (fee) => fee.studentId === studentId,
      );
      await Promise.all(studentFees.map((fee) => deleteFee(fee.id)));
      await deleteStudents(studentId);

      setStudentsDatabase((prev) => prev.filter((s) => s.id !== studentId));
      setFeeObligationsDatabase((prev) =>
        prev.filter((f) => f.studentId !== studentId),
      );

      if (selectedStudentProfileId === studentId) {
        setSelectedStudentProfileId("");
      }

      alert(
        `Successfully removed ${studentToDelete.name} from school records.`,
      );
    } catch (error) {
      alert(
        error instanceof Error
          ? error.message
          : "Failed to remove the student. Please try again.",
      );
      // Some fee rows may have been deleted before the failure — re-sync unless signed out.
      if (!(error instanceof ApiError && error.status === 401)) {
        try {
          setFeeObligationsDatabase(await getFees());
        } catch {
          /* keep the current local state */
        }
      }
    }
  }

  /**
   * LOGIC FOR: AdminEditStudentModal.tsx (Global Modal)
   * Persists both the student PATCH and the guardian PATCH (name/phone) so
   * changes survive a refresh instead of only living in local state.
   */
  async function handleSaveStudentProfileChanges(
    studentId: string,
    updatedStudentName: string,
    updatedParentName: string,
    updatedPhoneNumber: string,
    hasTransport: boolean = false,
    transportFee: number = 1000,
  ) {
    try {
      await updateStudents(studentId, {
        studentName: updatedStudentName,
        phone: updatedPhoneNumber,
        hasTransport,
        transportFee: hasTransport ? transportFee : 0,
      });

      if (studentTargetForEdit?.parentId) {
        const guardian = parentsDatabase.find(
          (entry) => entry.id === studentTargetForEdit.parentId,
        );
        if (guardian) {
          await updateParent(guardian.id, {
            name: updatedParentName,
            phone: updatedPhoneNumber,
          });
        }
      }

      setStudentsDatabase((previousStudents) =>
        previousStudents.map((student) =>
          student.id === studentId
            ? {
                ...student,
                name: updatedStudentName,
                hasTransport,
                transportFee: hasTransport ? transportFee : undefined,
              }
            : student,
        ),
      );

      if (studentTargetForEdit?.parentId) {
        setParentsDatabase((previousGuardians) =>
          previousGuardians.map((guardian) =>
            guardian.id === studentTargetForEdit.parentId
              ? {
                  ...guardian,
                  name: updatedParentName,
                  phone: updatedPhoneNumber,
                }
              : guardian,
          ),
        );
      }
    } catch (error) {
      alert(
        error instanceof Error
          ? error.message
          : "Failed to save changes. Check the backend connection.",
      );
      // Re-sync from the server so the UI never shows unsaved data, unless signed out.
      if (!(error instanceof ApiError && error.status === 401)) {
        try {
          const [parentsFromDb, studentsFromDb] = await Promise.all([
            getParents(),
            getStudents(),
          ]);
          setParentsDatabase(parentsFromDb);
          setStudentsDatabase(studentsFromDb);
        } catch {
          /* keep the current local state */
        }
      }
    }
  }

  /**
   * LOGIC FOR: AdminAssignFeesForm.tsx (Admin Tab: fees)
   */
  async function handleBatchGenerateClassFees(
    targetGradeClass: string,
    targetAcademicMonth: string,
    feeAmount: number,
    academicYear: number,
  ) {
    try {
      const result = await assignBulkFees({
        targetClass: targetGradeClass,
        targetMonth: targetAcademicMonth,
        assignFees: feeAmount,
        academicYear: academicYear,
      });

      // Refresh fees from the database so UI stays in sync
      const updatedFees = await getFees();
      setFeeObligationsDatabase(updatedFees);

      alert(
        `Successfully generated ${result.count} fee obligations for Class ${targetGradeClass} (${targetAcademicMonth} ${academicYear}).`,
      );
    } catch (error) {
      alert(error instanceof Error ? error.message : "Failed to assign fees");
    }
  }

  /**
   * LOGIC FOR: AdminPromoteClass.tsx (Admin Tab: promotion)
   * Persists each promotion via PATCH so grade changes survive a refresh.
   */
  async function handleExecuteAnnualPromotion(studentIdsToPromote: string[]) {
    if (studentIdsToPromote.length === 0) return;

    const currentGradeIndex = gradeArray.indexOf(selectedGradeForFilter);
    const nextGradeLevel =
      currentGradeIndex < gradeArray.length - 1
        ? gradeArray[currentGradeIndex + 1]
        : "Graduated";

    const results = await Promise.allSettled(
      studentIdsToPromote.map((studentId) =>
        updateStudents(studentId, { grade: nextGradeLevel }),
      ),
    );

    const promotedIds = studentIdsToPromote.filter(
      (_, index) => results[index].status === "fulfilled",
    );
    const failedCount = studentIdsToPromote.length - promotedIds.length;

    if (promotedIds.length > 0) {
      setStudentsDatabase((previousStudents) =>
        previousStudents.map((student) =>
          promotedIds.includes(student.id)
            ? { ...student, gradeName: nextGradeLevel }
            : student,
        ),
      );
    }

    if (failedCount === 0) {
      alert(
        `Promoted ${promotedIds.length} students from Class ${selectedGradeForFilter} to Class ${nextGradeLevel}!`,
      );
    } else {
      alert(
        `Promoted ${promotedIds.length} students, but ${failedCount} could not be saved. Check the backend connection and try again.`,
      );
    }
  }

  // --------------------------------------------------------------------------
  // DERIVED SELECTORS
  // --------------------------------------------------------------------------
  const editStudentGuardian = studentTargetForEdit
    ? parentsDatabase.find(
        (guardian) => guardian.id === studentTargetForEdit.parentId,
      )
    : undefined;

  const activeSelectedStudent = studentsDatabase.find(
    (student) => student.id === selectedStudentProfileId,
  );

  const activeStudentFinancials = getStudentFinancialSummary(
    selectedStudentProfileId,
    feeObligationsDatabase,
    paymentsDatabase,
  );

  useEffect(() => {
    if (!isAdminMenuOpen) return;
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setIsAdminMenuOpen(false);
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [isAdminMenuOpen]);

  // ---> THE BOUNCER <---
  // If they don't have a token (isLoggedIn is false), stop everything and show the Login Page
  if (!isLoggedIn) {
    return <LoginPage onLogin={login} sessionMessage={authNotice} />;
  }

  const adminNavItems: Array<{
    id: AdminTab;
    label: string;
    headingPrimary: string;
    headingMuted: string;
    Icon: typeof TrendingUpIcon;
  }> = [
    { id: "overview", label: "Overview & Audit", headingPrimary: "Overview", headingMuted: "& Audit", Icon: TrendingUpIcon },
    { id: "students", label: "Class Roster & Enrollment", headingPrimary: "Class Roster", headingMuted: "& Enrollment", Icon: UsersIcon },
    { id: "fees", label: "Generate Class Fees", headingPrimary: "Generate Class", headingMuted: "Fees", Icon: CalendarIcon },
    { id: "promotion", label: "Class Promotion", headingPrimary: "Class", headingMuted: "Promotion", Icon: ArrowRightIcon },
  ];

  const activeAdminItem =
    adminNavItems.find((item) => item.id === activeAdminTab) ??
    adminNavItems[0];

  if (activeUserRole === "admin") {
    return (
      <div className="min-h-dvh bg-[#f9f9f9] font-kindstep text-[#161618] lg:p-2.5">
        {isAdminMenuOpen && (
          <div
            className="fixed inset-0 z-40 bg-black/25 backdrop-blur-[1px] lg:hidden"
            onClick={() => setIsAdminMenuOpen(false)}
            aria-hidden="true"
          />
        )}

        {/* Fixed Left Sidebar (Kindstep shell) */}
        <aside
          className={`fixed inset-y-0 left-0 z-50 w-[270px] bg-[#f9f9f9]/85 backdrop-blur-[6px] transition-transform duration-200 ease-out lg:z-20 lg:translate-x-0 lg:bg-transparent lg:backdrop-blur-none ${
            isAdminMenuOpen
              ? "translate-x-0 border-r border-[#e6e8ea] shadow-[0_12px_32px_-4px_rgba(0,0,0,0.10)]"
              : "-translate-x-full"
          }`}
          aria-label="Admin Sidebar"
        >
          <div className="flex h-full flex-col px-5 pb-5 pt-6">
            <div className="flex items-center justify-between border-b border-[#e6e8ea] pb-5">
              <div className="inline-flex items-center gap-2.5">
                <span className="grid size-8 shrink-0 place-items-center rounded-[8px] bg-[#167e4b] text-white">
                  <SchoolIcon className="size-[18px]" />
                </span>
                <span className="text-[19.84px] font-semibold leading-none tracking-[-0.02em] text-[#161618]">
                  FeeEase
                </span>
              </div>
              <button
                type="button"
                className="grid size-8 cursor-pointer place-items-center rounded-[8px] text-[#525252] transition-colors hover:bg-black/[0.05] hover:text-[#161618] focus-visible:outline-[#161618] lg:hidden"
                onClick={() => setIsAdminMenuOpen(false)}
                aria-label="Close navigation menu"
              >
                <XIcon className="size-4" />
              </button>
            </div>

            <p className="mt-6 text-xs font-medium uppercase tracking-[0.04em] text-[#707070]">
              Menu
            </p>
            <nav className="mt-3 flex flex-col gap-1" aria-label="Admin Sub Navigation">
              {adminNavItems.map(({ id, label, Icon }) => {
                const isActive = activeAdminTab === id;
                return (
                  <button
                    key={id}
                    type="button"
                    aria-current={isActive ? "page" : undefined}
                    className={`group flex h-9 w-full cursor-pointer items-center gap-2 rounded-[10px] border px-2.5 text-left text-[13.5px] transition-[color,background-color,box-shadow,transform] duration-150 focus-visible:outline-[#167e4b] active:scale-[0.98] ${
                      isActive
                        ? "border-[#167e4b]/90 bg-[#167e4b]/90 font-semibold text-white shadow-[0_1px_2px_rgba(0,0,0,0.05)] backdrop-blur-[2px]"
                        : "border-transparent bg-transparent font-normal text-[#6b6b70] hover:bg-black/[0.03] hover:text-[#161618]"
                    }`}
                    onClick={() => {
                      setActiveAdminTab(id);
                      setIsAdminMenuOpen(false);
                    }}
                  >
                    <Icon
                      className={`size-[17px] shrink-0 transition-colors ${
                        isActive ? "text-white" : "text-[#707070] group-hover:text-[#161618]"
                      }`}
                    />
                    <span className="truncate">{label}</span>
                  </button>
                );
              })}
            </nav>

            <div className="mt-auto">
              <div className="rounded-[10px] border border-[#e6e8ea] bg-white p-2.5 shadow-[0_1px_2px_rgba(0,0,0,0.05)]">
                <div className="flex items-center gap-2.5">
                  <span className="grid size-9 shrink-0 place-items-center rounded-full border border-[#e6e8ea] bg-[#f5f5f5] text-[#161618]">
                    <ShieldIcon className="size-4" />
                  </span>
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-semibold leading-tight text-[#161618]">
                      Admin Office
                    </p>
                    <p className="truncate text-xs text-[#707070]">
                      Kashmir Academic
                    </p>
                  </div>
                </div>
                <button
                  type="button"
                  className="mt-2.5 inline-flex h-8 w-full cursor-pointer items-center justify-center rounded-[8px] border border-[#e6e8ea] bg-white px-3 text-[13px] font-medium text-[#161618] shadow-[0_1px_2px_rgba(0,0,0,0.05)] transition-colors duration-150 hover:bg-[#fafafa] focus-visible:outline-[#161618]"
                  onClick={logout}
                >
                  Sign Out
                </button>
              </div>
            </div>
          </div>
        </aside>

        {/* Main Floating White Sheet */}
        <div className="min-h-dvh bg-white lg:ml-[262px] lg:min-h-[calc(100dvh-20px)] lg:rounded-[24px] lg:border lg:border-[#e6e8ea]">
          <header
            className="sticky top-0 z-30 flex h-16 items-center justify-between gap-3 border-b border-[#e6e8ea] bg-white/85 px-4 backdrop-blur lg:rounded-t-[24px] lg:px-6"
            role="banner"
          >
            <div className="flex min-w-0 items-center gap-2.5">
              <button
                type="button"
                className="grid size-9 shrink-0 cursor-pointer place-items-center rounded-[8px] border border-[#e6e8ea] bg-white text-[#161618] shadow-[0_1px_2px_rgba(0,0,0,0.05)] hover:bg-[#fafafa] focus-visible:outline-[#161618] lg:hidden"
                onClick={() => setIsAdminMenuOpen(true)}
                aria-label="Open navigation menu"
              >
                <MenuIcon className="size-[18px]" />
              </button>
              <h1 className="truncate text-[18px] font-semibold leading-tight tracking-[-0.025em] text-[#161618] sm:text-[22px] lg:text-[24px]">
                {activeAdminItem.headingPrimary}{" "}
                <span className="text-[#707070]">{activeAdminItem.headingMuted}</span>
              </h1>
            </div>

            <button
              type="button"
              className="inline-flex h-8 shrink-0 cursor-pointer items-center justify-center rounded-[8px] border border-[#e6e8ea] bg-white px-3 text-[13px] font-medium text-[#161618] shadow-[0_1px_2px_rgba(0,0,0,0.05)] hover:bg-[#fafafa] focus-visible:outline-[#161618] lg:hidden"
              onClick={logout}
            >
              Sign Out
            </button>
          </header>

          <main className="px-4 pb-10 pt-5 sm:px-6 lg:px-6">
            {dataLoadError && (
              <div
                className="mb-5 rounded-[10px] border border-[#fbe3e3] bg-[#fbf2f0] px-4 py-3 text-sm font-medium text-[#b91c1c]"
                role="alert"
              >
                <strong>Could not load school records:</strong> {dataLoadError} —
                check the backend connection and refresh the page.
              </div>
            )}

            {isLoadingSchoolData ? (
              <div
                className="flex flex-col items-center justify-center gap-3 px-4 py-16 text-[#6b6b70]"
                role="status"
                aria-live="polite"
              >
                <span
                  className="size-8 animate-btn-spin rounded-full border-2 border-[#e6e8ea] border-t-[#161618]"
                  aria-hidden="true"
                />
                <p className="text-sm text-[#161618]">Loading school records…</p>
              </div>
            ) : (
              <>
                {/* TAB 1: Overview & Audit (Kindstep layout) */}
                {activeAdminTab === "overview" && (
                  <div className="flex flex-col gap-4">
                    <AdminCollectionsSummary payments={paymentsDatabase} />
                    <AdminPaymentHistory
                      payments={paymentsDatabase}
                      students={studentsDatabase}
                    />
                  </div>
                )}

                {/* TAB 2: Class Roster & Enrollment (Kindstep layout) */}
                {activeAdminTab === "students" && (
                  <AdminClassRoster
                    students={studentsDatabase}
                    parents={parentsDatabase}
                    feeObligations={feeObligationsDatabase}
                    payments={paymentsDatabase}
                    selectedGrade={selectedGradeForFilter}
                    classGrade={gradeArray}
                    onSelectGrade={setSelectedGradeForFilter}
                    onEditStudent={handleInitiateStudentEdit}
                    onDeleteStudent={handleDeleteStudent}
                    onOpenEnroll={() => setIsAddStudentModalOpen(true)}
                  />
                )}

                {/* TAB 3: Batch Generate Class Fees (Kindstep layout) */}
                {activeAdminTab === "fees" && (
                  <AdminAssignFeesForm
                    assignFees={standardTuitionFeeInput}
                    pickClass={gradeArray}
                    pickMonth={months}
                    feeObligations={feeObligationsDatabase}
                    students={studentsDatabase}
                    onInputChange={setStandardTuitionFeeInput}
                    onSubmitFeesForm={handleBatchGenerateClassFees}
                  />
                )}

                {/* TAB 4: Annual Class Promotion Tool (Kindstep layout) */}
                {activeAdminTab === "promotion" && (
                  <AdminPromoteClass
                    gradeClass={gradeArray}
                    gradeStudents={studentsDatabase.filter(
                      (student) => student.gradeName === selectedGradeForFilter,
                    )}
                    selectedGrade={selectedGradeForFilter}
                    onDropdownChange={setSelectedGradeForFilter}
                    onPromoteSubmit={handleExecuteAnnualPromotion}
                  />
                )}
              </>
            )}
          </main>
        </div>

        {/* Enroll New Student & Guardian Modal */}
        <AdminAddStudentForm
          classGrade={gradeArray}
          isOpen={isAddStudentModalOpen}
          onClose={() => setIsAddStudentModalOpen(false)}
          onAddStudent={async (data) => {
            await handleEnrollStudentAccount(data);
            setIsAddStudentModalOpen(false);
          }}
          onClassChange={setSelectedGradeForFilter}
        />

        {/* Global Student & Guardian Record Edit Modal */}
        <AdminEditStudentModal
          student={studentTargetForEdit}
          parent={editStudentGuardian}
          isOpen={isEditStudentRecordModalOpen}
          onClose={() => setIsEditStudentRecordModalOpen(false)}
          onSave={handleSaveStudentProfileChanges}
        />
      </div>
    );
  }

  return (
    <div className="flex min-h-screen flex-col">
      {/* 1. Global Navigation Header (Role is locked, no longer toggleable!) */}
      <Header role={activeUserRole} onLogout={logout} />

      <main className="mx-auto w-full max-w-[1240px] px-6 pb-16 pt-8 max-[768px]:px-4 max-[768px]:pb-12 max-[768px]:pt-5 max-[480px]:px-3 max-[480px]:pb-10 max-[480px]:pt-4">
        {dataLoadError && (
          <div
            className="mb-6 rounded-[8px] border border-danger-border bg-danger-bg px-4 py-[0.65rem] text-[0.82rem] font-semibold leading-[1.5] text-danger-text"
            role="alert"
          >
            <strong>Could not load school records:</strong> {dataLoadError} —
            check the backend connection and refresh the page.
          </div>
        )}

        {isLoadingSchoolData ? (
          <div
            className="flex flex-col items-center justify-center gap-[0.9rem] px-4 py-[4.5rem] text-text-secondary"
            role="status"
            aria-live="polite"
          >
            <span
              className="size-[34px] animate-btn-spin rounded-full border-[3px] border-card-border border-t-emerald-primary"
              aria-hidden="true"
            />
            <p className="mb-[0.2rem] text-[0.92rem] text-text-primary">
              Loading school records…
            </p>
          </div>
        ) : (
          <>
            {/* =================================================================== */}
            {/* PARENT PORTAL VIEW                                                  */}
            {/* =================================================================== */}
            {activeUserRole === "parent" && (
              <div>
                <nav
                  className="mb-6 flex flex-wrap items-center justify-center gap-2 rounded-[14px] border border-card-border bg-white p-[0.45rem] shadow-card max-[700px]:grid max-[700px]:grid-cols-2 max-[420px]:grid-cols-1"
                  aria-label="Parent Portal Navigation"
                >
                  <button
                    type="button"
                    className={`inline-flex min-h-[44px] cursor-pointer items-center justify-center gap-[0.45rem] whitespace-nowrap rounded-[8px] border-0 px-[1.15rem] py-[0.65rem] font-sans text-[0.82rem] transition-all duration-[160ms] ease-in-out ${
                      activeParentTab === "home"
                        ? "bg-emerald-gradient font-extrabold text-white shadow-emerald-glow"
                        : "bg-transparent font-bold text-text-secondary hover:bg-emerald-light hover:text-emerald-dark"
                    }`}
                    onClick={() => setActiveParentTab("home")}
                  >
                    <SchoolIcon className="size-4 shrink-0" />
                    <span>Home</span>
                  </button>
                  <button
                    type="button"
                    className={`inline-flex min-h-[44px] cursor-pointer items-center justify-center gap-[0.45rem] whitespace-nowrap rounded-[8px] border-0 px-[1.15rem] py-[0.65rem] font-sans text-[0.82rem] transition-all duration-[160ms] ease-in-out ${
                      activeParentTab === "connect"
                        ? "bg-emerald-gradient font-extrabold text-white shadow-emerald-glow"
                        : "bg-transparent font-bold text-text-secondary hover:bg-emerald-light hover:text-emerald-dark"
                    }`}
                    onClick={() => setActiveParentTab("connect")}
                  >
                    <UsersIcon className="size-4 shrink-0" />
                    <span>Connect School</span>
                  </button>
                  <button
                    type="button"
                    className={`inline-flex min-h-[44px] cursor-pointer items-center justify-center gap-[0.45rem] whitespace-nowrap rounded-[8px] border-0 px-[1.15rem] py-[0.65rem] font-sans text-[0.82rem] transition-all duration-[160ms] ease-in-out ${
                      activeParentTab === "payment"
                        ? "bg-emerald-gradient font-extrabold text-white shadow-emerald-glow"
                        : "bg-transparent font-bold text-text-secondary hover:bg-emerald-light hover:text-emerald-dark"
                    }`}
                    onClick={() => setActiveParentTab("payment")}
                  >
                    <WalletIcon className="size-4 shrink-0" />
                    <span>Submit Payment</span>
                  </button>
                  <button
                    type="button"
                    className={`inline-flex min-h-[44px] cursor-pointer items-center justify-center gap-[0.45rem] whitespace-nowrap rounded-[8px] border-0 px-[1.15rem] py-[0.65rem] font-sans text-[0.82rem] transition-all duration-[160ms] ease-in-out ${
                      activeParentTab === "history"
                        ? "bg-emerald-gradient font-extrabold text-white shadow-emerald-glow"
                        : "bg-transparent font-bold text-text-secondary hover:bg-emerald-light hover:text-emerald-dark"
                    }`}
                    onClick={() => setActiveParentTab("history")}
                  >
                    <ReceiptIcon className="size-4 shrink-0" />
                    <span>Payment History</span>
                  </button>
                </nav>

                {activeParentTab === "connect" && <ConnectToSchool />}

                {activeParentTab === "home" && (
                  <div className="grid grid-cols-[minmax(260px,0.8fr)_minmax(0,1.2fr)] items-start gap-6 max-[960px]:grid-cols-1 max-[960px]:gap-5">
                    <ParentStudentSelector
                      students={studentsDatabase}
                      selectedStudentId={selectedStudentProfileId}
                      onSelectStudent={setSelectedStudentProfileId}
                      onConnectToSchool={() => setActiveParentTab("connect")}
                    />
                    {activeSelectedStudent && <FeeDetail student={activeSelectedStudent} feeObligations={feeObligationsDatabase} payments={paymentsDatabase} />}
                  </div>
                )}

                {activeParentTab === "payment" && activeSelectedStudent && (
                  <PayFeesForm student={activeSelectedStudent} netPendingBalance={activeStudentFinancials.netBalance} onPayFee={handleProcessPayment} />
                )}

                {activeParentTab === "history" && (
                  <PaymentHistory payments={paymentsDatabase.filter((receipt) => receipt.belongsTo === selectedStudentProfileId)} />
                )}
              </div>
            )}
          </>
        )}
      </main>
    </div>
  );
}

export default App;
