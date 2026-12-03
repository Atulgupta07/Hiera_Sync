import { TaskResponse } from "../types";

export interface TaskVerificationState {
  isCompleted: boolean;
  verifiedProgress: string;
  verifiedProgNum: number;
  isVerifiedWork: boolean;
  isCreationApproved: boolean;
  isPendingReview: boolean;
  badgeLabel: string | null;
}

/**
 * Evaluates whether a task genuinely has an HOD/Admin verification or activation approval,
 * preventing unverified 0% Pending tasks from displaying a false "✓ Approved" badge.
 */
export function getTaskVerificationState(task: TaskResponse): TaskVerificationState {
  const statusUpper = (task.status || "").trim().toUpperCase();
  const isCompleted = statusUpper === "COMPLETED" || statusUpper === "COMPLETE";
  const verifiedProgress = task.verified_progress || task.progress || "0%";
  const verifiedProgNum = parseInt(String(verifiedProgress).replace("%", ""), 10) || 0;
  const verStatus = (task.verification_status || "").trim().toUpperCase();
  const approvalStatus = (task.approval_status || "").trim().toUpperCase();
  const hasReviewer = Boolean(task.verified_by || task.verified_at || task.approved_by);

  const isCreationApproved = approvalStatus === "APPROVED";
  const isVerifiedWork =
    verStatus === "APPROVED" &&
    (isCompleted || verifiedProgNum > 0 || (hasReviewer && isCreationApproved));

  const isPendingReview =
    verStatus === "PENDING" ||
    task.status === "Awaiting Approval" ||
    approvalStatus === "PENDING";

  let badgeLabel: string | null = null;
  if (isVerifiedWork) {
    if (isCompleted) {
      badgeLabel = "✓ Approved";
    } else if (verifiedProgNum > 0) {
      badgeLabel = `✓ Approved (${verifiedProgress})`;
    } else if (isCreationApproved) {
      badgeLabel = "✓ Task Approved";
    }
  } else if (isCreationApproved && !isCompleted) {
    badgeLabel = "✓ Task Approved";
  }

  return {
    isCompleted,
    verifiedProgress,
    verifiedProgNum,
    isVerifiedWork,
    isCreationApproved,
    isPendingReview,
    badgeLabel,
  };
}
