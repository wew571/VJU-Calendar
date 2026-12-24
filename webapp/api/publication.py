"""Serve the last committed publication, even while a new dataset is being prepared."""
from flask import g, jsonify, request

from api.common import loi
from database import load_meta_json
from domain.response import build_data_response
from state import STATE


def capture_publication():
    data = build_data_response(STATE["data"])
    data.update(guestResult=STATE["guestResult"], residentResult=STATE["residentResult"],
                phamVi=None, publishedPlanId=g.applying["planId"], sourceLabel="Lịch đã công bố")
    # Publication and FATE downloads do not need staff contacts or availability forms.
    private = {"email", "phone", "teacherEmail", "teacherPhone", "availabilitySlots",
               "availabilityWindows", "submissions", "hoanTac", "notes", "overrides"}

    def public(value):
        if isinstance(value, dict):
            return {k: public(v) for k, v in value.items() if k not in private}
        if isinstance(value, (tuple, list)):
            return [public(v) for v in value]
        return value

    return public(data)


def viewer_schedule():
    if g.get("current_user", {}).get("role") != "viewer":
        return
    endpoint = request.endpoint
    if endpoint in {"hoc_chung.api_hoc_chung_list", "lecturers.api_manual_lecturers", "bo_qua.api_bo_qua_xem"}:
        return loi("Chỉ được xem lịch đã công bố.", 403)
    if endpoint not in {"data.api_data", "data.api_state", "solve.api_results",
                        "export.api_manual_export", "export.api_manual_export_loc",
                        "export.api_manual_export_luoi"}:
        return
    if request.headers.get("X-Plan-Id"):
        return loi("Không có quyền xem phương án riêng.", 403)
    published = load_meta_json("published_schedule")
    if endpoint == "data.api_state":
        return jsonify(hasData=bool(published), hasGuestResult=bool(published and published["guestResult"]),
                       hasResidentResult=bool(published and published["residentResult"]), overridesCount=0)
    if not published:
        return loi("Chưa có lịch được công bố.", 400)
    if endpoint == "data.api_data":
        return jsonify(published)
    if endpoint == "solve.api_results":
        return jsonify({k: published[k] for k in ("guestResult", "residentResult", "phamVi", "publishedPlanId")})
    expected = request.headers.get("X-Published-Plan")
    if expected is not None and expected != published["publishedPlanId"]:
        return loi("Lịch công bố đã đổi. Hãy tải lại trước khi xuất.", 409)
    g.published_classes = published["classes"]
