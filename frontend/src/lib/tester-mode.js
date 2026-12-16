import { useSyncExternalStore } from 'react';

// "Chế độ kiểm thử" (BL10 / AC-00.10): các nút tự sinh giờ rảnh (đơn lẻ trong
// ngăn kéo giảng viên và "Khai toàn bộ giờ rảnh") chỉ hiện khi bật chế độ này.
// Mặc định TẮT; chỉ vai trò có quyền cập nhật giờ rảnh cơ hữu mới thấy công tắc
// (xem AppTopbar). Cùng mẫu store với lib/theme.js, lưu localStorage.
export const TESTER_MODE_KEY = 'vju.testerMode';

function load() {
  try {
    return localStorage.getItem(TESTER_MODE_KEY) === '1';
  } catch {
    return false;
  }
}

let current = load();
const listeners = new Set();

export function getTesterMode() {
  return current;
}

export function setTesterMode(on) {
  const next = Boolean(on);
  if (next === current) return;
  current = next;
  try {
    localStorage.setItem(TESTER_MODE_KEY, next ? '1' : '0');
  } catch {
    /* ignore */
  }
  listeners.forEach((l) => l());
}

function subscribe(listener) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export function useTesterMode() {
  return useSyncExternalStore(subscribe, getTesterMode, getTesterMode);
}
