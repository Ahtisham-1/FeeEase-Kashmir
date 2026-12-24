export type Role = "admin" | "parent";
export type FeeType = "tuition" | "tuition+transport";
export type FeeStatus = "paid" | "partially_paid" | "pending" | "cancelled";
export type PaymentStatus =
  | "SUCCESS"
  | "FAILED"
  | "REVERSED"
  | "REFUNDED"
  | "OVERPAYMENT_REFUND_NEEDED"
  | "PENDING";

export type GatewayProvider = "razorpay";

export type PaymentOrderStatus =
  | "CREATED"
  | "PENDING"
  | "SETTLED"
  | "FAILED"
  | "EXPIRED"
  | "OVERPAYMENT_REFUND_NEEDED";

export interface CurrentUser {
  id: number;
  email: string;
  role: Role;
  parentId: number | null;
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
  feeId?: string;
  paymentMode?: string;
  gatewayProvider?: string | null;
  gatewayOrderId?: string | null;
  gatewayPaymentId?: string | null;
}

export interface PaymentOrder {
  id: number;
  schoolId: number;
  feeId: number;
  userId: number;
  expectedAmount: number;
  currency: string;
  gatewayProvider: GatewayProvider;
  gatewayOrderId: string | null;
  status: string;
  createdAt: string;
  expiresAt: string;
}

export interface PaymentAllocation {
  feeId: string;
  amount: number;
}
