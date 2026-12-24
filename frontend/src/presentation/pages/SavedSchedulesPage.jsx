import { useEffect, useState } from "react";
import { changePlan, getPlan, listPlans } from "../../services/schedulerService";
import { selection } from "../../services/planSelection";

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

export default function SavedSchedulesPage({ role }) {
  const [history, setHistory] = useState(null);
  const [id, setId] = useState("");
  const [compare, setCompare] = useState("");
  const [details, setDetails] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [name, setName] = useState("");
  const [target, setTarget] = useState("");
  const canSchedule = ["assistant", "gdct"].includes(role);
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
  }, [id, compare]);

  if (!canSchedule) return <p>Bản đã lưu dành cho người có quyền xếp lịch.</p>;
  const mine = plan && plan.ownerId === history.userId;
  const editable = plan && !plan.stale && plan.status === "draft" && !busy;

  async function perform(action) {
    if (action === "apply" && !window.confirm("Áp dụng " + plan.name + " vào lịch chính thức?")) return;
    setBusy(true);
    setError("");
    try {
      const body = action === "clone" && name.trim() ? { name: name.trim() }
        : action === "share" ? { assistantId: target ? Number(target) : null } : {};
      const result = await changePlan(plan, action, body);
      if (action === "apply") return openSchedule(null);
      if (action === "clone") return openSchedule(result.plan);
      if (selection.headers("/api/results")["X-Plan-Id"] === id) selection.select(result.plan);
      setHistory(await listPlans());
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  return <section className="space-y-4 text-sm">
    {error && <p role="alert" className="text-destructive">{error}</p>}
    {!history && !error && <p>Đang tải phương án…</p>}
    {history?.plans.length === 0 && <p>Chưa có phương án. Xếp thử hoặc kéo thả một buổi để tạo nháp.</p>}
    {plan && <div className="grid items-start gap-4 xl:grid-cols-[18rem_1fr]">
      <aside className="max-h-[70vh] space-y-2 overflow-auto">
        {history.plans.map(p => <button key={p.planId} disabled={busy} type="button" aria-label={p.name}
          aria-pressed={p.planId === id} className={button + " w-full text-left aria-pressed:border-primary"}
          onClick={() => { setId(p.planId); setCompare(""); setName(""); setTarget(""); setError(""); }}>
          <strong>{p.name}</strong>
          <span className="block text-xs text-muted-foreground">{describe(p)}</span>
          {p.status === "applied" ? "Đã áp dụng" : p.stale ? "Nền đã đổi" : "Bản nháp"}
          {p.ownerId !== history.userId && " · Được chia sẻ"}
        </button>)}
      </aside>
      <div className="min-w-0 space-y-3 rounded-xl border bg-card p-4">
        <h2 className="text-lg font-semibold">{plan.name}</h2>
        <p>{describe(plan)}</p>
        {plan.appliedAt && <p>Đã áp dụng bởi tài khoản #{plan.appliedBy} · {new Date(plan.appliedAt).toLocaleString("vi-VN")}</p>}
        {plan.stale && <p>Nền đã đổi. Không thể áp dụng trực tiếp bản này.</p>}
        <div className="flex flex-wrap items-center gap-2">
          <label>So sánh với <select className={control} value={compare} onChange={e => setCompare(e.target.value)}>
            <option value="">Không so sánh</option>
            {history.plans.filter(p => p.planId !== id && p.datasetId === plan.datasetId)
              .map(p => <option key={p.planId} value={p.planId}>{p.name}</option>)}
          </select></label>
          {mine && <button className={button} disabled={!editable} onClick={() => openSchedule(plan)}>Mở nháp</button>}
          {role === "assistant" && <button className={button + " bg-primary text-primary-foreground hover:bg-primary/90"}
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
          {history.assistants.length > 0 && <div className="flex flex-wrap items-center gap-2">
            <select className={control} aria-label="Trợ lý khoa" value={target} onChange={e => setTarget(e.target.value)}>
              <option value="">Chọn trợ lý khoa</option>
              {history.assistants.map(u => <option key={u.id} value={u.id}>{u.username}</option>)}
            </select>
            <button className={button} disabled={!target && !plan.sharedWith} onClick={() => perform("share")}>
              {target || !plan.sharedWith ? "Chia sẻ để xem và áp dụng" : "Thu hồi chia sẻ"}
            </button>
            {plan.sharedWith && <span>Đang chia sẻ với {history.assistants.find(u => u.id === plan.sharedWith)?.username}</span>}
          </div>}
        </>}
        {details && <Grid left={details[0]} right={details[1]} name={plan.name} other={other?.name} />}
      </div>
    </div>}
  </section>;
}
