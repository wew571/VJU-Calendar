// Dinh nghia chuan 27 cot (A..AA) theo file mau 'Giảng dạy cho FATE & BJS'
// cung cac ham tien ich tao dong trong, nhan ban ma lop va dan vung copy tu Excel.

export const DEFAULT_SEMESTER_LABEL = "HỌC KỲ 1 NĂM HỌC 2026-2027";

export const TEMPLATE_COLUMNS = [
  { key: "tt", col: "A", label: "TT", width: 58, align: "center", placeholder: "1" },
  { key: "courseCode", col: "B", label: "Mã học phần", width: 108, align: "center", placeholder: "FTH2002" },
  { key: "courseName", col: "C", label: "Tên học phần", width: 220, align: "left", placeholder: "Tên học phần" },
  { key: "credits", col: "D", label: "Số TC", width: 66, align: "center", placeholder: "2" },
  { key: "classCode", col: "E", label: "Mã lớp HP", width: 112, align: "center", placeholder: "FTH2002-1" },
  { key: "soTiet", col: "F", label: "Số tiết", width: 68, align: "center", placeholder: "3", title: "Số tiết/buổi khi để trống giờ (tự xếp)" },
  { key: "ltCredits", col: "G", label: "Lý thuyết", group: "creditsDist", width: 76, align: "center", placeholder: "30" },
  { key: "thCredits", col: "H", label: "Thực hành", group: "creditsDist", width: 76, align: "center", placeholder: "0" },
  { key: "cohort", col: "I", label: "Khóa", width: 92, align: "center", list: "tpl-cohorts", placeholder: "VJU2026" },
  { key: "program", col: "J", label: "CTĐT", width: 106, align: "center", list: "tpl-programs", placeholder: "FTH" },
  { key: "expectedStudents", col: "K", label: "Số SV", width: 72, align: "center", placeholder: "40" },
  { key: "thu", col: "L", label: "Thứ", group: "time", width: 72, align: "center", placeholder: "2..7" },
  { key: "tietDau", col: "M", label: "Tiết đầu", group: "time", width: 74, align: "center", placeholder: "2" },
  { key: "tietCuoi", col: "N", label: "Tiết cuối", group: "time", width: 74, align: "center", placeholder: "5" },
  { key: "teacherTitle", col: "O", label: "Học hàm, HV", group: "teacher", width: 96, align: "center", list: "tpl-titles", placeholder: "TS." },
  { key: "teacherName", col: "P", label: "Họ và tên", group: "teacher", width: 180, align: "left", placeholder: "Nguyễn Văn A" },
  { key: "teacherOrg", col: "Q", label: "Cơ quan công tác", group: "teacher", width: 210, align: "left", list: "tpl-orgs", placeholder: "Trường Đại học Việt Nhật" },
  { key: "teacherEmail", col: "R", label: "Email", group: "teacher", width: 185, align: "left", placeholder: "gv@vju.ac.vn" },
  { key: "teacherPhone", col: "S", label: "Số điện thoại", group: "teacher", width: 120, align: "left", placeholder: "09xxxxxxxx" },
  { key: "teachingHoursLt", col: "T", label: "Lý thuyết", group: "hours", width: 76, align: "center", placeholder: "30" },
  { key: "teachingHoursTh", col: "U", label: "Thực hành", group: "hours", width: 76, align: "center", placeholder: "0" },
  { key: "location", col: "V", label: "Địa điểm", width: 112, align: "center", list: "tpl-locations", placeholder: "Hòa Lạc" },
  { key: "teachingMode", col: "W", label: "Hình thức", width: 110, align: "center", list: "tpl-modes", placeholder: "Trực tiếp" },
  { key: "language", col: "X", label: "Ngôn ngữ", width: 108, align: "center", list: "tpl-languages", placeholder: "Tiếng Việt" },
  { key: "otherRequirements", col: "Y", label: "Yêu cầu khác", width: 170, align: "left", placeholder: "" },
  { key: "notes", col: "Z", label: "Ghi chú", width: 200, align: "left", placeholder: "" },
  { key: "coordinatorOverride", col: "AA", label: "GV điều phối HP", width: 165, align: "left", placeholder: "" },
];

export const DATALIST_OPTIONS = {
  "tpl-cohorts": ["VJU2026", "VJU2025", "VJU2024", "VJU2023", "VJU2022"],
  "tpl-programs": ["BCSE", "FTH", "ESAS", "MJM", "ECE", "ESCT", "BICA", "BJS", "FTH+ESAS", "BCSE+MJM"],
  "tpl-titles": ["GS.TS.", "PGS.TS.", "TS.", "ThS.", "Kỹ sư"],
  "tpl-orgs": [
    "Trường Đại học Việt Nhật",
    "Phòng Đào tạo điều phối",
    "Viện Toán học, Viện Hàn lâm Khoa học và Công nghệ Việt Nam",
    "Trường ĐH Công nghệ, ĐHQGHN",
    "Đại học Bách khoa Hà Nội",
  ],
  "tpl-locations": ["Hòa Lạc", "Mỹ Đình", "Online"],
  "tpl-modes": ["Trực tiếp", "Online", "LMS", "Kết hợp"],
  "tpl-languages": ["Tiếng Việt", "Tiếng Anh", "Tiếng Nhật"],
};

let _nextRowUid = 1;

export function createEmptyRow(overrides = {}) {
  const base = { _uid: `r_${Date.now()}_${_nextRowUid++}` };
  for (const col of TEMPLATE_COLUMNS) {
    base[col.key] = overrides[col.key] != null ? String(overrides[col.key]) : "";
  }
  return base;
}

export function createBlankRows(count = 8) {
  return Array.from({ length: count }, () => createEmptyRow());
}

export function hydrateRows(rawRows) {
  if (!Array.isArray(rawRows) || rawRows.length === 0) return createBlankRows(8);
  return rawRows.map((r) => createEmptyRow(r || {}));
}

export function stripRowMeta(rows) {
  return rows.map((r) => {
    const clean = {};
    for (const col of TEMPLATE_COLUMNS) {
      clean[col.key] = r[col.key] ?? "";
    }
    return clean;
  });
}

export function rowHasContent(row) {
  return TEMPLATE_COLUMNS.some((col) => String(row?.[col.key] || "").trim() !== "");
}

export function isCoTeacherRow(row) {
  const noCourse =
    !String(row?.courseCode || "").trim() &&
    !String(row?.courseName || "").trim() &&
    !String(row?.classCode || "").trim();
  return noCourse && Boolean(String(row?.teacherName || "").trim());
}

export function shortSemesterLabel(semesterLabel) {
  const s = String(semesterLabel || "").trim().replace(/\s+/g, " ");
  const m = /(?:học\s*kỳ|hk)\s*(\d+).*?(\d{4}\s*[-–]\s*\d{4})/i.exec(s);
  if (m) return `HK${m[1]} năm ${m[2].replace(/\s+/g, "")}`;
  return s || "HK hiện tại";
}

export function nextClassCode(code) {
  const s = String(code || "").trim();
  if (!s) return "";
  const m = /^(.*?)([-_.])(\d+)$/.exec(s);
  if (m) return `${m[1]}${m[2]}${Number(m[3]) + 1}`;
  return `${s}-2`;
}

/**
 * Tach du lieu copy tu Excel / Google Sheets (TSV co ho tro dau ngoac kep chua
 * ky tu xuong dong ben trong o nhu "5\n6").
 */
export function parseClipboardTsv(text) {
  const rows = [];
  let row = [];
  let cell = "";
  let inQuotes = false;
  const s = String(text || "");

  for (let i = 0; i < s.length; i++) {
    const ch = s[i];
    if (inQuotes) {
      if (ch === '"' && s[i + 1] === '"') {
        cell += '"';
        i++;
      } else if (ch === '"') {
        inQuotes = false;
      } else {
        cell += ch;
      }
      continue;
    }
    if (ch === '"' && cell === "") {
      inQuotes = true;
    } else if (ch === "\t") {
      row.push(cell);
      cell = "";
    } else if (ch === "\r" && s[i + 1] === "\n") {
      row.push(cell);
      rows.push(row);
      row = [];
      cell = "";
      i++;
    } else if (ch === "\n" || ch === "\r") {
      row.push(cell);
      rows.push(row);
      row = [];
      cell = "";
    } else {
      cell += ch;
    }
  }
  if (cell !== "" || row.length > 0) {
    row.push(cell);
    rows.push(row);
  }
  // Bo dong rong cuoi do Excel luon kem \r\n cuoi clipboard
  while (rows.length > 1 && rows[rows.length - 1].every((c) => c === "")) {
    rows.pop();
  }
  return rows;
}
