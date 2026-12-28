# -*- coding: utf-8 -*-
"""API cho tab 'Mẫu thời khóa biểu' (khuon chuan 27 cot A..AA).

Moi vai tro da dang nhap deu co the:
  - GET  /api/manual/template/meta           lay dinh nghia 27 cot + dong mau tham khao
  - GET  /api/manual/template/blank.xlsx     tai khuon mau trong (.xlsx) de sua tren Excel
  - POST /api/manual/template/export         xuat bang dang sua tren web ra file .xlsx
  - POST /api/manual/template/parse          mo 1 file .xlsx len bang mau de sua tiep (khong ghi STATE)
  - GET  /api/manual/template/from-current   keo du lieu hien tai sang ban nhap mau

Rieng Tro ly khoa (quyen manage_data):
  - POST /api/manual/template/import-preview day thang bang mau vao buoc xem truoc 2 buoc
"""

from copy import deepcopy

from flask import Blueprint, g, jsonify, request, send_file

from api.common import loi
from api.import_excel import XLSX_MIME
from domain import import_sessions
from domain.excel_preview import build_import_preview_response
from domain.excel_rows import build_manual_data_from_rows
from domain.merge import gop_manual_data
from domain.response import build_classes_list
from state import STATE

import fate_import
import fate_template

bp = Blueprint("template", __name__)


def _safe_filename(semester_label, prefix="Mau-TKB"):
    clean = "".join(c for c in (semester_label or "").strip() if c not in '\\/:*?"<>|').strip()
    return f"{prefix}.{clean}.xlsx" if clean else f"{prefix}.xlsx"


@bp.get("/api/manual/template/meta")
def api_template_meta():
    return jsonify({
        "defaultSemester": fate_template.DEFAULT_SEMESTER_LABEL,
        "sheetName": fate_template.MAIN_SHEET_NAME,
        "columns": fate_template.TEMPLATE_COLUMNS,
        "sampleRows": fate_template.SAMPLE_ROWS,
    })


@bp.get("/api/manual/template/blank.xlsx")
def api_template_blank_xlsx():
    semester = (request.args.get("semester") or "").strip() or fate_template.DEFAULT_SEMESTER_LABEL
    include_examples = (request.args.get("includeExamples") or "").strip().lower() in ("1", "true", "yes")
    buf = fate_template.build_fate_template_workbook(
        rows=None,
        semester_label=semester,
        include_examples=include_examples,
    )
    prefix = "Mau-TKB-Co-Vi-Du" if include_examples else "Mau-TKB-Trong"
    return send_file(buf, as_attachment=True, download_name=_safe_filename(semester, prefix),
                     mimetype=XLSX_MIME)


@bp.post("/api/manual/template/export")
def api_template_export():
    body = request.get_json(silent=True) or {}
    if not isinstance(body, dict):
        return loi("Nội dung yêu cầu không hợp lệ.")
    semester = (body.get("semesterLabel") or "").strip() or fate_template.DEFAULT_SEMESTER_LABEL
    rows = body.get("rows")
    if rows is not None and not isinstance(rows, list):
        return loi("rows phải là danh sách.")
    include_examples = bool(body.get("includeExamples"))
    buf = fate_template.build_fate_template_workbook(
        rows=rows,
        semester_label=semester,
        include_examples=include_examples,
    )
    return send_file(buf, as_attachment=True, download_name=_safe_filename(semester, "FATE.TKB"),
                     mimetype=XLSX_MIME)


@bp.post("/api/manual/template/parse")
def api_template_parse():
    f = request.files.get("file")
    if f is None or not f.filename:
        return loi("Chưa chọn file .xlsx.")
    parsed, err = fate_template.parse_workbook_to_template_rows(f)
    if err:
        return loi(err)
    return jsonify({
        "fileName": f.filename,
        **parsed,
    })


@bp.get("/api/manual/template/from-current")
def api_template_from_current():
    clear_times = (request.args.get("clearTimes") or "").strip().lower() in ("1", "true", "yes")
    if "published_classes" in g:
        classes = g.published_classes
    elif STATE.get("data") is not None:
        classes = build_classes_list(STATE["data"])
    else:
        return loi("Hệ thống chưa có dữ liệu học phần hiện tại.")
    rows = fate_template.classes_to_template_rows(classes, clear_times=clear_times)
    return jsonify({"rows": rows, "count": len(rows)})


@bp.post("/api/manual/template/import-preview")
def api_template_import_preview():
    body = request.get_json(silent=True) or {}
    if not isinstance(body, dict):
        return loi("Nội dung yêu cầu không hợp lệ.")
    semester = (body.get("semesterLabel") or "").strip() or fate_template.DEFAULT_SEMESTER_LABEL
    rows = body.get("rows")
    if not isinstance(rows, list) or not rows:
        return loi("Bảng mẫu đang trống — hãy nhập ít nhất 1 dòng môn học trước khi đưa vào Dữ liệu học phần.")

    buf = fate_template.build_fate_template_workbook(rows=rows, semester_label=semester)
    result, err = fate_import.read_rows(buf)
    if err:
        return loi(err)
    if not result["rows"]:
        return loi("Không có dòng học phần hợp lệ nào trong bảng mẫu.")

    data, err_rows, canh_bao_gv = build_manual_data_from_rows(result["rows"])
    file_name = _safe_filename(semester, "Mau-TKB")
    pending = {
        "data": data,
        "fileName": file_name,
        "sheet": result["sheet"],
        "result": result,
    }
    response = build_import_preview_response(result, data, err_rows, canh_bao_gv, file_name)
    current = STATE["data"]
    response["existingCount"] = len(current["sections"]) if current else 0
    response["mergePreview"] = (
        gop_manual_data(deepcopy(current), deepcopy(data))
        if current
        else {"soLopThem": len(data["sections"]), "soLopTrung": 0}
    )
    response.update(import_sessions.register(g.current_user["id"], "schedule", pending))
    return jsonify(response)
