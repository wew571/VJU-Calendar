// fetch wrapper mong - goi cung-origin qua Vite dev proxy (vite.config.js
// chuyen tiep /api/* sang Flask tren 127.0.0.1:5055), khong can CORS.
import { selection, bindAccount } from "./planSelection";

let csrfToken = null;
let base = {};
let dataRequest = 0;

function headersFor(method, body) {
  const headers = {};
  if (body) headers["Content-Type"] = "application/json";
  if (!["GET", "HEAD", "OPTIONS"].includes(method) && csrfToken) {
    headers["X-CSRF-Token"] = csrfToken;
  }
  return headers;
}

async function request(path, { method = "GET", body, headers } = {}) {
  const active = selection;
  const readId = path === "/api/data" ? ++dataRequest : null;
  const selected = active.headers(path);
  const officialWrite = method !== "GET" && !path.startsWith("/api/auth/");
  const res = await fetch(path, {
    method,
    headers: { ...headersFor(method, body), ...(officialWrite ? base : {}), ...selected, ...headers },
    body: body ? JSON.stringify(body) : undefined,
  });
  const json = await res.json().catch(() => null);
  if (!res.ok) {
    const message = json?.error || `Loi HTTP ${res.status}`;
    const err = new Error(message);
    // Gan status + body tren Error - /api/move-lesson tra ve 409 kem
    // {conflict: {...}} khi o do co van de va chua ghi ly do. Caller (drag-drop
    // handler) can doc duoc conflict de mo hop thoai, khong chi thay thong bao loi.
    err.status = res.status;
    err.body = json;
    throw err;
  }
  if (active === selection) {
    // A late /results from the previous selection must not undo opening a clone.
    if (json?.plan && !path.startsWith("/api/plans")) {
      const now = active.headers(path);
      if (now["X-Plan-Id"] === selected["X-Plan-Id"] && now["X-Plan-Version"] === selected["X-Plan-Version"]) {
        active.select(json.plan);
      }
    }
    if (path === "/api/data" || (officialWrite && (json?.classes || path.startsWith("/api/config")))) {
      if (readId !== null && readId !== dataRequest) return json;
      if (officialWrite) dataRequest++;
      const dataset = res.headers?.get?.("X-Dataset-Id");
      if (json?.publishedPlanId) base = { "X-Published-Plan": json.publishedPlanId };
      else if (dataset) base = { "X-Dataset-Id": dataset, "X-Revision": res.headers.get("X-Revision") };
    }
  }
  return json;
}

/** Tai file len (multipart). KHONG dat Content-Type - de trinh duyet tu sinh
 *  kem boundary; dat tay se lam Flask khong tach duoc phan file. */
export async function apiUpload(path, file, field = "file") {
  const form = new FormData();
  form.append(field, file);
  const res = await fetch(path, {
    method: "POST",
    headers: headersFor("POST"),
    body: form,
  });
  const json = await res.json().catch(() => null);
  if (!res.ok) {
    const err = new Error(json?.error || `Loi HTTP ${res.status}`);
    err.status = res.status;
    err.body = json;
    throw err;
  }
  return json;
}

/** TAI FILE ve may qua POST.
 *
 *  Vi sao khong dung `window.location.href = "/api/..."` nhu truoc: xuat theo bo
 *  loc phai GUI LEN danh sach dang hien (co khi vai tram id, va ca ban do luoi),
 *  khong nhet vao query string duoc. Ma apiPost thi luon parse JSON nen khong
 *  nhan duoc file nhi phan - phai doc blob rieng o day.
 *
 *  Loi tu backend van la JSON (vd "bo loc khong con lop nao") nen phai doc thu
 *  JSON truoc khi coi la file, khong thi nguoi dung tai ve mot file .xlsx hong
 *  chua dung mot cau bao loi. */
export async function apiDownload(path, body, tenFileMacDinh = "tai-ve.xlsx") {
  const res = await fetch(path, {
    method: "POST",
    headers: { ...headersFor("POST", true), ...base, ...selection.headers(path) },
    body: JSON.stringify(body ?? {}),
  });
  if (!res.ok) {
    const json = await res.json().catch(() => null);
    const err = new Error(json?.error || `Loi HTTP ${res.status}`);
    err.status = res.status;
    err.body = json;
    throw err;
  }
  // Ten file do backend dat (Content-Disposition) - giu dung quy uoc
  // FATE.TKB.<hoc ky>.xlsx thay vi tu bia ten o hai noi.
  const cd = res.headers.get("Content-Disposition") || "";
  const khop = /filename\*?=(?:UTF-8'')?"?([^";]+)"?/i.exec(cd);
  const ten = khop ? decodeURIComponent(khop[1]) : tenFileMacDinh;

  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = ten;
  document.body.appendChild(a);
  a.click();
  a.remove();
  // Thu hoi ngay se lam Firefox huy download dang bat dau - hen mot nhip.
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
  return ten;
}

export const apiGet = (path) => request(path);
export const apiPost = (path, body, headers) => request(path, { method: "POST", body, headers });
export const apiPut = (path, body) => request(path, { method: "PUT", body });
export const apiPatch = (path, body) => request(path, { method: "PATCH", body });
export const apiDelete = (path) => request(path, { method: "DELETE" });

export const getSystemConfig = () => apiGet("/api/config");
export const updateSystemConfig = (config) => apiPut("/api/config", { config });
export const resetSystemConfig = () => apiPost("/api/config/reset", {});

export const listUsers = () => apiGet("/api/users");
export const createUserAccount = (payload) => apiPost("/api/users", payload);
export const updateUserAccount = (userId, payload) => apiPatch(`/api/users/${userId}`, payload);

export async function getAuthSession() {
  const result = await apiGet("/api/auth/session");
  base = {};
  bindAccount(result.user?.id);
  csrfToken = result.authenticated ? result.csrfToken : null;
  return result;
}

export async function login(username, password) {
  const result = await apiPost("/api/auth/login", { username, password });
  base = {};
  bindAccount(result.user?.id);
  csrfToken = result.csrfToken;
  return result;
}

export async function logout() {
  try {
    return await apiPost("/api/auth/logout", {});
  } finally {
    selection.select(null);
    bindAccount(null);
    base = {};
    csrfToken = null;
  }
}
