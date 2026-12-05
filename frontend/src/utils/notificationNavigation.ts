import { NotificationResponse } from "../types";

export type NotificationCategory =
  | "task"
  | "approval"
  | "goal"
  | "calendar"
  | "task_request"
  | "employees"
  | "ai"
  | "system";

export function getNotificationCategory(notif: Partial<NotificationResponse>): NotificationCategory {
  const entityType = (notif.entity_type || "").toLowerCase();
  const typeLower = (notif.type || "").toLowerCase();
  const routePath = (notif.target_route || "").split("?")[0].toLowerCase();

  if (entityType === "task_request" || routePath === "/task-requests") {
    return "task_request";
  }
  if (entityType === "approval" || routePath === "/approvals" || typeLower.includes("approval")) {
    return "approval";
  }
  if (
    entityType === "goal" ||
    entityType === "goal_proposal" ||
    routePath === "/goals" ||
    typeLower.includes("goal") ||
    typeLower.includes("milestone") ||
    typeLower.includes("proposal")
  ) {
    return "goal";
  }
  if (
    entityType === "event" ||
    routePath === "/calendar" ||
    typeLower.includes("calendar") ||
    typeLower.includes("event") ||
    typeLower.includes("reminder")
  ) {
    return "calendar";
  }
  if (
    entityType === "employee" ||
    entityType === "join_request" ||
    routePath === "/employees" ||
    typeLower.includes("employee") ||
    typeLower.includes("faculty") ||
    typeLower.includes("join")
  ) {
    return "employees";
  }
  if (entityType === "ai" || routePath === "/ai" || typeLower.includes("ai")) {
    return "ai";
  }
  if (
    entityType === "task" ||
    routePath === "/tasks" ||
    typeLower.includes("task") ||
    typeLower.includes("assignment") ||
    typeLower.includes("mention") ||
    typeLower.includes("comment") ||
    typeLower.includes("revision") ||
    typeLower.includes("reassignment") ||
    typeLower.includes("report")
  ) {
    return "task";
  }
  if (typeLower.includes("request")) {
    return "task_request";
  }
  return "system";
}

export function extractNotificationSearchHint(notif: Partial<NotificationResponse>): string {
  const message = notif.message || "";
  const title = notif.title || "";

  // New task assignment multiline format: "New task assigned by ...:\n<title>\nDeadline: ..."
  const lines = message
    .split(/\r?\n/)
    .map((l) => l.trim())
    .filter(Boolean);
  if (lines.length >= 2 && lines[0].toLowerCase().includes("new task assigned by")) {
    return lines[1];
  }

  // Single-quoted title inside message: e.g. '...task title...'
  const quotedMatch = message.match(/'([^']{3,120})'/);
  if (quotedMatch?.[1]) {
    return quotedMatch[1].trim();
  }

  // Colon suffix on title (excluding generic prefixes)
  const genericPrefixes = new Set([
    "new task assigned",
    "task assigned",
    "task approved",
    "revision required",
    "approval request",
    "you were mentioned",
    "new comment on task",
    "ai recommendation",
    "faculty activity update",
    "task report submitted",
    "task request approved",
    "task request rejected",
  ]);
  const titleLower = title.trim().toLowerCase();
  if (!genericPrefixes.has(titleLower)) {
    const colonIdx = title.indexOf(":");
    if (colonIdx !== -1 && colonIdx < title.length - 3) {
      return title.slice(colonIdx + 1).trim();
    }
  }

  return "";
}

export function getNotificationTargetUrl(
  notif: Partial<NotificationResponse>,
  userRole?: string
): string {
  const category = getNotificationCategory(notif);
  const role = (userRole || "").trim().toUpperCase();
  const isStudent = role === "STUDENT" || role === "STUDENT_REP";
  const isManager = role === "ADMIN" || role === "HOD" || role === "PRINCIPAL";

  // Determine raw base path + preserve existing query params if valid internal route
  const rawRoute = (notif.target_route || "").trim();
  let basePath = "";
  const params = new URLSearchParams();

  if (rawRoute.startsWith("/")) {
    const [pathPart, queryPart] = rawRoute.split("?");
    basePath = pathPart || "/dashboard";
    if (queryPart) {
      new URLSearchParams(queryPart).forEach((v, k) => params.set(k, v));
    }
  } else {
    const defaultRouteMap: Record<NotificationCategory, string> = {
      task: "/tasks",
      approval: "/approvals",
      goal: "/goals",
      calendar: "/calendar",
      task_request: "/task-requests",
      employees: "/employees",
      ai: "/ai",
      system: "/dashboard",
    };
    basePath = defaultRouteMap[category];
  }

  // Role-aware route fallback so View never strands a user on an inaccessible screen
  if (basePath === "/join-department") {
    basePath = "/dashboard";
  } else if ((basePath === "/employees" || basePath === "/reports") && !isManager) {
    basePath = category === "task" ? "/tasks" : "/dashboard";
  } else if (isStudent && ["/approvals", "/goals", "/task-requests"].includes(basePath)) {
    if (category === "calendar" || (notif.title || "").toLowerCase().includes("event")) {
      basePath = "/calendar";
    } else if (category === "task" || (notif.title || "").toLowerCase().includes("task")) {
      basePath = "/tasks";
    } else {
      basePath = "/dashboard";
    }
  }

  // Attach deep-link identifiers or search hints for target pages
  const entityId = notif.entity_id?.trim();
  const entityType = (notif.entity_type || "").toLowerCase();
  const hint = extractNotificationSearchHint(notif);

  if (basePath === "/tasks") {
    if (entityId && (entityType === "task" || !entityType)) {
      params.set("taskId", entityId);
    } else if (!params.has("taskId") && hint) {
      params.set("q", hint);
    }
  } else if (basePath === "/approvals") {
    if (entityId) {
      if (entityType === "task") {
        params.set("taskId", entityId);
      } else if (entityType === "event") {
        params.set("eventId", entityId);
      } else {
        params.set("approvalId", entityId);
      }
    } else if (hint) {
      params.set("q", hint);
    }
  } else if (basePath === "/goals") {
    const isProposal =
      entityType === "goal_proposal" ||
      (notif.title || "").toLowerCase().includes("proposal") ||
      (notif.message || "").toLowerCase().includes("proposal");
    if (isProposal) {
      params.set("tab", "proposals");
      if (entityId) params.set("proposalId", entityId);
      else if (hint) params.set("q", hint);
    } else if (entityId) {
      params.set("goalId", entityId);
    } else if (hint) {
      params.set("q", hint);
    }
  } else if (basePath === "/calendar") {
    if (entityId) {
      params.set("eventId", entityId);
    } else if (hint) {
      params.set("q", hint);
    }
  } else if (basePath === "/task-requests") {
    if (entityId) {
      params.set("requestId", entityId);
    } else if (hint) {
      params.set("q", hint);
    }
  } else if (basePath === "/employees") {
    if (entityId) {
      params.set("employeeId", entityId);
    } else if (hint) {
      params.set("q", hint);
    }
  }

  const queryString = params.toString();
  return queryString ? `${basePath}?${queryString}` : basePath;
}
