// ==========================================
// FeeEase V3 - Centralized Domain Types
// ==========================================

export type Role = "admin" | "parent";
export type AdminTab = "overview" | "students" | "fees" | "promotion";

export type FeeType = "tuition" | "tuition+transport";
export type FeeStatus = "paid" | "partially_paid" | "pending" | "cancelled";
export type PaymentStatus =
  | "SUCCESS"
  | "FAILED"
  | "REVERSED"
  | "REFUNDED"
  | "OVERPAYMENT_REFUND_NEEDED"
  | "PENDING";

export interface Parent {
  id: string;
  name: string;
  phone: string;
}

export interface Student {
  id: string;
  name: string;
  parentId: string;
  gradeName: string;
  hasTransport?: boolean;
  transportFee?: number;
}

export interface FeeObligation {
  id: string;
  studentId: string;
  feeAmount: number;
  month: string;
  academicYear: number;
  feeType: FeeType;
  feeStatus: FeeStatus;
}

export interface Payment {
  id: string;
  amount: number;
  dateTime: string;
  belongsTo: string;
  status: PaymentStatus;
}

export interface NewStudentData {
  studentName: string;
  parentName: string;
  parentId?: number;
  phone: string;
  grade: string;
  tuitionFee: number;
  hasTransport: boolean;
  transportFee?: number;
}

/** Partial student fields accepted by PATCH /api/students/{id}. */
export interface UpdateStudentData {
  studentName?: string;
  parentId?: number;
  phone?: string;
  grade?: string;
  tuitionFee?: number;
  hasTransport?: boolean;
  transportFee?: number;
}

/** Fields accepted by PATCH /api/parents/{id}. */
export interface UpdateParentData {
  name: string;
  phone: string;
}


export interface AssignFeesPayload {
  targetClass: string;
  targetMonth: string;
  assignFees: number;
  academicYear: number;
}

