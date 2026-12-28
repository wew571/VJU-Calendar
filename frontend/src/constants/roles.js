export const ROLE_DEFINITIONS = {
  gdct: {
    label: "Giám đốc CT",
    initials: "GĐ",
    description: "Quản lý giảng viên thỉnh giảng và xếp lịch trong CTĐT được chọn.",
    pages: ["schedule", "template", "data", "history", "guide"],
    dataSubKeys: ["availability"],
    canManageGuests: true,
    canEditResidentAvailability: false,
    canSchedule: true,
    scheduleScope: "program",
    canSubmitPlan: true,
  },
  dpct: {
    label: "Điều phối CT",
    initials: "ĐP",
    description: "Quản lý hồ sơ và giờ có thể dạy của giảng viên thỉnh giảng.",
    pages: ["data", "template", "guide"],
    dataSubKeys: ["availability"],
    canManageGuests: true,
    canEditResidentAvailability: false,
    canSchedule: false,
    scheduleScope: null,
  },
  assistant: {
    label: "Trợ lý khoa",
    initials: "TK",
    description: "Quản lý dữ liệu học phần, giảng viên thỉnh giảng, giờ rảnh cơ hữu, cấu hình hệ thống, phân quyền và xếp lịch toàn trường.",
    pages: ["schedule", "template", "manual", "data", "history", "guide", "system"],
    dataSubKeys: ["hours", "availability"],
    canManageData: true,
    canManageGuests: true,
    canEditResidentAvailability: true,
    canManageSystem: true,
    canSchedule: true,
    scheduleScope: "school",
    canReviewPlan: true,
    canPublishPlan: true,
  },
  resident: {
    label: "Giảng viên cơ hữu",
    initials: "GV",
    description: "Khai báo giờ rảnh cho hồ sơ giảng viên được gán với tài khoản.",
    pages: ["data", "template", "guide"],
    dataSubKeys: ["availability"],
    canManageGuests: false,
    canEditResidentAvailability: false,
    canDeclareOwnAvailability: true,
    canSchedule: false,
    scheduleScope: null,
  },
  viewer: {
    label: "Xem thôi",
    initials: "XT",
    description: "Chỉ tra cứu lịch và nhật ký.",
    pages: ["schedule", "template", "history", "guide"],
    dataSubKeys: [],
    canManageGuests: false,
    canEditResidentAvailability: false,
    canDeclareOwnAvailability: false,
    canSchedule: false,
    scheduleScope: null,
  },
};

export function isRole(role) {
  return Object.prototype.hasOwnProperty.call(ROLE_DEFINITIONS, role);
}

export function getRoleDefinition(role) {
  if (role === "staff" || role === "editor") return ROLE_DEFINITIONS.assistant;
  return ROLE_DEFINITIONS[role] ?? ROLE_DEFINITIONS.viewer;
}

export function allowedDataSubKeys(role) {
  return getRoleDefinition(role).dataSubKeys;
}

export function clampPageForRole(page, role) {
  const allowedPages = getRoleDefinition(role).pages;
  return allowedPages.includes(page) ? page : allowedPages[0];
}

export function clampSubForRole(page, sub, role) {
  if (page === "system") {
    return ["config", "users"].includes(sub) ? sub : "config";
  }
  if (page !== "data") return sub;
  const allowed = allowedDataSubKeys(role);
  return allowed.includes(sub) ? sub : allowed[0] ?? null;
}
