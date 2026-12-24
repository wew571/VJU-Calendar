const paths = new Set([
  "/api/results", "/api/solve-guest", "/api/solve-resident", "/api/solve-automatic",
  "/api/move-lesson", "/api/clear-override", "/api/teacher-replacement/discard",
  "/api/manual/save-schedule", "/api/manual/export-luoi",
]);

export function planStore(storage, account) {
  const key = "vju.plan." + account;
  return {
    select(plan) {
      if (plan) storage.set(key, JSON.stringify({ planId: plan.planId, version: plan.version }));
      else storage.delete(key);
    },
    headers(path) {
      if (!paths.has(path)) return {};
      const plan = JSON.parse(storage.get(key) || "null");
      return plan ? { "X-Plan-Id": plan.planId, "X-Plan-Version": String(plan.version) } : {};
    },
  };
}

export let selection = planStore(new Map(), null);
export function bindAccount(id) {
  selection = planStore({
    set: (k, v) => sessionStorage.setItem(k, v),
    get: (k) => sessionStorage.getItem(k),
    delete: (k) => sessionStorage.removeItem(k),
  }, id);
}
