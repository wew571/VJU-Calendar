// Dung du lieu cho che do "BANG CHUONG TRINH" trong toan man hinh - bo cuc
// giong sheet TKB giay khoa van dung: hang = (Ngay, Tiet, Gio), cot = chuong
// trinh dao tao gom theo khoa, mot buoi nhieu tiet gop DOC dung so tiet.
//
// Khac voi LUOI (cot = ngay, cac buoi trung gio xep canh nhau): o day mot buoi
// xuat hien o MOI cot (khoa, chuong trinh) ma lop do phuc vu - lop "BCSE+MJM"
// hien o ca 2 cot, y nhu sheet giay cho sinh vien moi nganh doc cot cua minh.

import { DAY_LABELS } from "./dayPeriod";

// Gio chuan tung tiet theo khuon sheet TKB: tiet 50 phut + 10 phut nghi,
// sang tiet 1-5 (7:00-11:50), nghi trua 12:00-13:00, chieu-toi tiet 6 tro di
// (tiet 6 = 13:00). Khop cot "Time" trong file ke hoach giang day goc.
const GIO_SANG = 7 * 60;
const GIO_CHIEU = 13 * 60;
const TIET_SANG = 5;
const PHUT_MOT_TIET = 50;
const BUOC_TIET = 60;

const fm = (m) => `${Math.floor(m / 60)}:${String(m % 60).padStart(2, "0")}`;

// Si so khoa mac dinh tham khao tu Google Sheet TKB chinh thuc FATE HK1 2026-2027.
const DEFAULT_HEADCOUNT = {
  VJU2026: { BCSE: 150, FTH: 55, EFTH: 55, ESAS: 20, MJM: 55, EMJM: 55, ECE: 50, ESCT: 100, BICA: 100 },
  VJU2025: { BCSE: 144, FTH: 40, EFTH: 40, ESAS: 9, MJM: 47, EMJM: 47, ECE: 66, ESCT: 103, BICA: 91 },
};

// Sau tiet 5 (11:00-11:50) co hang nghi trua 12:00-12:50 truoc tiet 6 (13:00-13:50).
export const NOON_BREAK_AFTER = 5;
export const NOON_BREAK_TIME = "12:00–12:50";

export function gioTiet(period) {
  const start =
    period < TIET_SANG ? GIO_SANG + period * BUOC_TIET : GIO_CHIEU + (period - TIET_SANG) * BUOC_TIET;
  return `${fm(start)}–${fm(start + PHUT_MOT_TIET)}`;
}

export function danhSachKhoa(lessons = []) {
  const set = new Set();
  for (const l of lessons) {
    if (l.day == null || l.period == null) continue;
    for (const k of l.cohortParts?.length ? l.cohortParts : []) set.add(k);
  }
  return [...set].sort((a, b) => b.localeCompare(a, "vi", { numeric: true }));
}

export function dungSheetChuongTrinh(lessons = [], numDays = 7, slotsPerDay = 12, cohortFilter = null) {
  const filtered = cohortFilter
    ? lessons.filter((l) => (l.cohortParts ?? []).includes(cohortFilter))
    : lessons;
  // TKB chinh thuc chi chay Thu 2 -> Thu 7; chi mo Thu CN khi thuc su co lop CN.
  const hasSunday = filtered.some((l) => l.day === 6);
  const visibleDays = hasSunday ? numDays : Math.min(numDays, 6);

  const colByKey = new Map(); // `${cohort}\n${program}` -> {cohort, program, maxStudents}
  const starts = new Map();
  const phongDtSet = new Map();
  const cuoi = (l) => Math.min((l.period ?? 0) + (l.duration || 1), slotsPerDay);

  for (const l of filtered) {
    if (l.day == null || l.period == null) continue;
    if (l.boQua || /phòng\s*(?:đào tạo|dt|đt)|jle.*điều phối|điều phối/i.test(l.teacherName || "")) {
      const keyDt = l.courseCode || l.courseName;
      if (keyDt && !phongDtSet.has(keyDt)) {
        phongDtSet.set(keyDt, { name: l.courseName, credits: l.credits ?? null });
      }
    }
    const khoas = cohortFilter ? [cohortFilter] : (l.cohortParts?.length ? l.cohortParts : ["—"]);
    const ctdt = l.programParts?.length ? l.programParts : [l.programLabel || "—"];
    for (const k of khoas) {
      for (const p of ctdt) {
        const key = `${k}\n${p}`;
        if (!colByKey.has(key)) colByKey.set(key, { cohort: k, program: p, maxStudents: null });
        if (l.expectedStudents != null && l.expectedStudents > 0) {
          const entry = colByKey.get(key);
          entry.maxStudents = Math.max(entry.maxStudents ?? 0, l.expectedStudents);
        }
        const cKey = `${key}|${l.day}|${l.period}`;
        if (!starts.has(cKey)) starts.set(cKey, { day: l.day, period: l.period, lessons: [] });
        starts.get(cKey).lessons.push(l);
      }
    }
  }

  // Gop cac o bi CHONG GIO vao o goc phu chung.
  const theoCotNgay = new Map();
  for (const [cKey, cell] of starts) {
    const ck = cKey.slice(0, cKey.lastIndexOf("|"));
    if (!theoCotNgay.has(ck)) theoCotNgay.set(ck, []);
    theoCotNgay.get(ck).push(cell);
  }

  const cells = new Map();
  const covered = new Set();
  const rowspan = new Map();
  for (const [ck, ds] of theoCotNgay) {
    ds.sort((a, b) => a.period - b.period);
    let goc = null;
    for (const cell of ds) {
      if (goc && cell.period < goc.cuoi) {
        goc.lessons.push(...cell.lessons);
        goc.cuoi = Math.max(goc.cuoi, ...cell.lessons.map(cuoi));
      } else {
        goc = { ...cell, cuoi: Math.max(cell.period + 1, ...cell.lessons.map(cuoi)) };
        cells.set(`${ck}|${cell.period}`, goc);
      }
    }
  }
  for (const [cKey, g] of cells) {
    rowspan.set(cKey, g.cuoi - g.period);
    const ck = cKey.slice(0, cKey.lastIndexOf("|"));
    for (let p = g.period + 1; p < g.cuoi; p++) covered.add(`${ck}|${p}`);
  }

  const khoaMap = new Map();
  for (const c of colByKey.values()) {
    if (!khoaMap.has(c.cohort)) khoaMap.set(c.cohort, []);
    khoaMap.get(c.cohort).push(c.program);
  }
  const khoas = [...khoaMap.keys()].sort((a, b) => a.localeCompare(b, "vi", { numeric: true }));
  for (const ds of khoaMap.values()) ds.sort((a, b) => a.localeCompare(b, "vi"));

  const columns = khoas.flatMap((k) =>
    khoaMap.get(k).map((p) => {
      const key = `${k}\n${p}`;
      const info = colByKey.get(key);
      const fallback = DEFAULT_HEADCOUNT[k]?.[p.toUpperCase()] ?? null;
      return {
        cohort: k,
        program: p,
        key,
        headcount: info?.maxStudents ?? fallback,
      };
    }),
  );

  return {
    days: DAY_LABELS.slice(0, visibleDays),
    slotsPerDay,
    khoas: khoas.map((k) => ({ cohort: k, programs: khoaMap.get(k) })),
    columns,
    cells,
    covered,
    rowspan,
    phongDtCourses: [...phongDtSet.values()],
    cellKey: (col, day, period) => `${col.key}|${day}|${period}`,
  };
}
