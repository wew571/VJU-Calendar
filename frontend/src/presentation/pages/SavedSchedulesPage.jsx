import { useEffect, useState } from "react";
import { changePlan, getPlan, listPlans } from "../../services/schedulerService";
import { ROLE_DEFINITIONS } from "../../constants/roles";
import { selection } from "../../services/planSelection";

const statuses = { draft: "Bản nháp", submitted: "Chờ duyệt", approved: "Đã duyệt",
  published: "Đã công bố", applied: "Đã áp dụng" };
const actions = { submit: "Gửi duyệt", approve: "Duyệt", return: "Trả lại", publish: "Công bố" };
const control = "rounded-md border bg-background px-3 py-2 text-sm disabled:opacity-50";
const button = control + " hover:bg-muted disabled:cursor-not-allowed";

function openSchedule(plan) {
  selection.select(plan);
  window.history.replaceState(null, "", "#p=schedule");
  window.location.reload();
}

function describe(plan) {
  const scope = [...(plan.scope?.programs || []), ...(plan.scope?.cohorts || [])].join(" · ");
  return [scope || "Toàn khoa", plan.creator, new Date(plan.createdAt).toLocaleString("vi-VN"),
    "Nền " + plan.baseRevision, "Phiên bản " + plan.version].join(" · ");
}

function index(detail) {
  return new Map(detail?.lessons.filter(l => l.slot != null).map(l => [l.id, l]));
}

function cell(lesson, detail) {
  if (!lesson) return "Chưa xếp";
  const day = Math.floor(lesson.slot / detail.slotsPerDay);
  const period = lesson.slot % detail.slotsPerDay + 1;
  return [day === 6 ? "CN" : "Thứ " + (day + 2), "tiết " + period, lesson.teacherName].join(" · ");
}

function Grid({ left, right, name, other }) {
  const a = index(left), b = index(right);
  const ids = [...new Set([...a.keys(), ...b.keys()])].filter(id => {
    if (!right) return true;
    const x = a.get(id), y = b.get(id);
    return x?.slot !== y?.slot || String(x?.teacherIds ?? x?.teacherId) !== String(y?.teacherIds ?? y?.teacherId);
  });
  return <>
    <p>{name} · {a.size}/{left.total} buổi có giờ
      {right && <> · {other} · {b.size}/{right.total} buổi có giờ · <strong>{ids.length} buổi khác nhau</strong></>}
    </p>
    <div className="max-h-[55vh] overflow-auto rounded-lg border">
      <table className="w-full text-left text-sm">
        <thead className="sticky top-0 bg-muted"><tr><th className="p-3">Buổi</th>
          <th>{name}</th>{right && <th>{other}</th>}</tr></thead>
        <tbody>{ids.map(id => {
          const row = a.get(id) || b.get(id);
          return <tr key={id} className="border-t">
            <td className="p-3">#{id} · {row.classCode} {row.courseName}</td>
            <td>{cell(a.get(id), left)}</td>{right && <td>{cell(b.get(id), right)}</td>}
          </tr>;
        })}</tbody>
      </table>
    </div>
  </>;
}

export default function SavedSchedulesPage({ role, onSubmitted }) {
  const [history, setHistory] = useState(null);
  const [id, setId] = useState("");
  const [compare, setCompare] = useState("");
  const [details, setDetails] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [name, setName] = useState("");
  const [target, setTarget] = useState("");
  const [reason, setReason] = useState("");
  const [notice, setNotice] = useState("");
  const permissions = ROLE_DEFINITIONS[role] ?? {};
  const canSchedule = permissions.canSchedule;
  const plan = history?.plans.find(p => p.planId === id);
  const other = history?.plans.find(p => p.planId === compare);

  useEffect(() => {
    if (!canSchedule) return;
    let active = true;
    listPlans().then(data => {
      if (!active) return;
      setHistory(data);
      setId(data.plans[0]?.planId || "");
    }).catch(e => setError(e.message));
    return () => { active = false; };
  }, [canSchedule]);

  useEffect(() => {
    if (!id) return;
    let active = true;
    setDetails(null);
    Promise.all([getPlan(id), compare ? getPlan(compare) : null])
      .then(data => { if (active) setDetails(data); })
      .catch(e => { if (active) setError(e.message); });
    return () => { active = false; };
  }, [id, compare, plan?.version]);

  if (!canSchedule) return (
    <div className="glass-panel text-muted-foreground rounded-xl border p-6 text-center text-sm">
      Bản đã lưu dành cho người có quyền xếp lịch.
    </div>
  );
  const mine = plan && plan.ownerId === history.userId;
  const editable = plan && !plan.stale && plan.status === "draft" && !busy;

  const assigned = plan && !mine && plan.sharedWith === history.userId && (!plan.stale || plan.canMerge);
  async function perform(action) {
    if (action === "publish" && !window.confirm("Công bố " + plan.name + "? Người xem sẽ thấy toàn bộ lịch chính thức sau khi áp dụng.")) return;
    if (action === "apply" && !window.confirm("Áp dụng " + plan.name + " vào lịch chính thức?")) return;
    setBusy(true);
    setNotice("");
    setError("");
    try {
      const body = action === "clone" && name.trim() ? { name: name.trim() }
        : action === "return" ? { reason: reason.trim() }
        : ["share", "submit"].includes(action) ? { assistantId: target ? Number(target) : null } : {};
      const result = await changePlan(plan, action, body);
      if (action === "apply" || action === "publish") return openSchedule(null);
      if (action === "clone") return openSchedule(result.plan);
      if (action === "submit") onSubmitted?.(id);
      if (selection.headers("/api/results")["X-Plan-Id"] === id) {
        selection.select(action === "submit" ? null : result.plan);
      }
      const next = await listPlans();
      setHistory(next);
      if (action === "return") {
        setId(next.plans[0]?.planId || "");
        setCompare("");
        setNotice("Đã trả lại cho GĐCT. Quyền xem kết thúc cho đến khi được gửi lại.");
      } else if (action === "submit") setNotice("Đã gửi duyệt. Bản này tạm khóa chỉnh sửa.");
      else if (action === "approve") setNotice("Đã duyệt. Lịch người xem chưa thay đổi.");
      setTarget("");
      setReason("");
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  return <section className="space-y-4 text-sm">
    {notice && <p role="status" className="rounded-lg bg-muted p-3">{notice}</p>}
    {error && <p role="alert" className="text-destructive">{error}</p>}
    {!history && !error && <p>Đang tải phương án…</p>}
    {history?.plans.length === 0 && (
      <div className="glass-panel text-muted-foreground rounded-xl border p-6 text-center text-sm">
        Chưa có phương án. Xếp thử hoặc kéo thả một buổi để tạo nháp.
      </div>
    )}
    {plan && <div className="grid items-start gap-4 xl:grid-cols-[18rem_1fr]">
      <aside className="max-h-[70vh] space-y-2 overflow-auto">
        {history.plans.map(p => <button key={p.planId} disabled={busy} type="button" aria-label={p.name}
          aria-pressed={p.planId === id} className={button + " w-full text-left aria-pressed:border-primary"}
          onClick={() => { setId(p.planId); setCompare(""); setName(""); setTarget(""); setReason(""); setNotice(""); setError(""); }}>
          <strong>{p.name}</strong>
          <span className="block text-xs text-muted-foreground">{describe(p)}</span>
          {statuses[p.status]}{p.stale && !p.appliedAt && " · Nền đã đổi"}
          {p.ownerId !== history.userId && " · Được chia sẻ"}
        </button>)}
      </aside>
      <div className="min-w-0 space-y-3 rounded-xl border bg-card p-4">
        <h2 className="text-lg font-semibold">{plan.name}</h2>
        <p>{describe(plan)}</p>
        {details?.[0].events?.length > 0 && <ol className="space-y-1 rounded-md bg-muted p-3">
          {details[0].events.map(event => <li key={event.version}>
            <strong>{actions[event.action]}</strong> · #{event.actorId} · {new Date(event.createdAt).toLocaleString("vi-VN")}
            {event.action === "submit" && <span> · Trợ lý #{event.reviewerId}</span>}
            {event.reason && <p className="break-words font-medium">{event.reason}</p>}
          </li>)}
        </ol>}
        {assigned && permissions.canReviewPlan && plan.status === "submitted" &&
          <div className="flex flex-wrap items-center gap-2">
            <button className={button} disabled={busy || !details} onClick={() => perform("approve")}>Duyệt</button>
            <input className={control + " flex-1"} maxLength={500} aria-label="Lý do trả lại"
              value={reason} placeholder="Lý do trả lại" onChange={e => setReason(e.target.value)} />
            <button className={button} disabled={busy || !reason.trim()} onClick={() => perform("return")}>Trả lại</button>
          </div>}
        {assigned && permissions.canPublishPlan && plan.status === "approved" &&
          <button className={button} disabled={busy || !details} onClick={() => perform("publish")}>Công bố</button>}
        {plan.appliedAt && <p>Đã áp dụng bởi tài khoản #{plan.appliedBy} · {new Date(plan.appliedAt).toLocaleString("vi-VN")}</p>}
        {plan.canMerge && <p>CTĐT khác đã công bố. Hệ thống sẽ kiểm tra lại xung đột trước khi ghép vào lịch hiện tại.</p>}
        {plan.stale && !plan.canMerge && <p>Nền đã đổi. Không thể áp dụng trực tiếp bản này.</p>}
        <div className="flex flex-wrap items-center gap-2">
          <label>So sánh với <select className={control} value={compare} onChange={e => setCompare(e.target.value)}>
            <option value="">Không so sánh</option>
            {history.plans.filter(p => p.planId !== id && p.datasetId === plan.datasetId)
              .map(p => <option key={p.planId} value={p.planId}>{p.name}</option>)}
          </select></label>
          {mine && <button className={button} disabled={!editable} onClick={() => openSchedule(plan)}>Mở nháp</button>}
          {mine && role === "assistant" && <button className={button + " bg-primary text-primary-foreground hover:bg-primary/90"}
            disabled={!editable} onClick={() => perform("apply")}>Áp dụng</button>}
        </div>
        {mine && plan.stale && plan.datasetId === history.datasetId &&
          <button className={button} disabled={busy} onClick={() => perform("clone")}>
            Khôi phục giờ tương thích thành nháp mới
          </button>}
        {mine && editable && <>
          <div className="flex flex-wrap gap-2">
            <input className={control} placeholder="Tên bản sao" maxLength={150} value={name} onChange={e => setName(e.target.value)} />
            <button className={button} onClick={() => perform("clone")}>Tạo bản sao và mở</button>
          </div>
          {permissions.canSubmitPlan && <p>Lớp liên CTĐT giữ nguyên để trợ lý xử lý riêng.
            {!history.assistants.length && " Chưa có trợ lý khoa đang hoạt động."}</p>}
          {history.assistants.length > 0 && <div className="flex flex-wrap items-center gap-2">
            <select className={control} aria-label="Trợ lý khoa" value={target} onChange={e => setTarget(e.target.value)}>
              <option value="">Chọn trợ lý khoa</option>
              {history.assistants.map(u => <option key={u.id} value={u.id}>{u.username}</option>)}
            </select>
            {permissions.canSubmitPlan && <button className={button} disabled={!target || busy}
              onClick={() => perform("submit")}>Gửi duyệt</button>}
            <button className={button} disabled={!target && !plan.sharedWith} onClick={() => perform("share")}>
              {target || !plan.sharedWith ? "Chia sẻ chỉ đọc" : "Thu hồi chia sẻ"}
            </button>
            {plan.sharedWith && <span>Đang chia sẻ với {history.assistants.find(u => u.id === plan.sharedWith)?.username}</span>}
          </div>}
        </>}
        {details && <Grid left={details[0]} right={details[1]} name={plan.name} other={other?.name} />}
      </div>
    </div>}
  </section>;
}
