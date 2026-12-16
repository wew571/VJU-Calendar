import { useCallback, useEffect, useMemo, useState } from "react";
import { AlertTriangle, CheckCircle2, UserPlus } from "lucide-react";
import { FormRow } from "@/components/shared/form-row";
import { Notice } from "@/components/shared/notice";
import { Panel } from "@/components/shared/panel";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { NativeSelect } from "@/components/ui/native-select";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { ROLE_DEFINITIONS } from "@/constants/roles";
import { useAppData } from "@/context/AppDataContext";
import { useEventLog } from "@/context/EventLogContext";
import { createUserAccount, listUsers, updateUserAccount } from "@/services/api";

const ROLE_OPTIONS = Object.entries(ROLE_DEFINITIONS).map(([value, def]) => ({
  value,
  label: def.label,
}));

export default function UserManagementPage({ currentUser }) {
  const appData = useAppData();
  const { log } = useEventLog();
  const [users, setUsers] = useState([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  // Form tạo tài khoản VJU mới
  const [username, setUsername] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState("gdct");
  const [program, setProgram] = useState("");
  const [teacherId, setTeacherId] = useState("");

  // Chỉnh sửa inline một tài khoản
  const [editingId, setEditingId] = useState(null);
  const [editDraft, setEditDraft] = useState(null);

  const loadUsers = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const res = await listUsers();
      setUsers(res.users || []);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadUsers();
  }, [loadUsers]);

  const availablePrograms = useMemo(() => {
    const set = new Set();
    for (const c of appData?.data?.classes || []) {
      for (const p of c.programParts || []) {
        if (p) set.add(p);
      }
    }
    return [...set].sort();
  }, [appData?.data?.classes]);

  const residentTeachers = useMemo(() => {
    const raw = appData?.data?.teachers || [];
    const list = Array.isArray(raw) ? raw : Object.values(raw);
    return list.filter((t) => t && t.type === "RESIDENT");
  }, [appData?.data?.teachers]);

  const handleCreate = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const payload = {
        username: username.trim(),
        email: email.trim() || null,
        password,
        role,
        // ĐPCT: CTĐT tuy chon (rong = quan ly toan bo GV thinh giang dung chung).
        program: role === "gdct" || role === "dpct" ? program.trim() || null : null,
        teacherId: role === "resident" ? Number(teacherId) : null,
      };
      const res = await createUserAccount(payload);
      setUsers((prev) => [...prev, res.user].sort((a, b) => a.username.localeCompare(b.username)));
      setUsername("");
      setEmail("");
      setPassword("");
      setProgram("");
      setTeacherId("");
      setNotice(`Đã tạo tài khoản ${res.user.username} (${res.user.roleLabel}).`);
      log?.(`Tạo tài khoản VJU: ${res.user.username} (${res.user.role}).`, "success");
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const startEdit = (u) => {
    setEditingId(u.id);
    setEditDraft({
      email: u.email || "",
      role: u.role,
      program: u.program || "",
      teacherId: u.teacherId ? String(u.teacherId) : "",
      password: "",
    });
    setError("");
    setNotice("");
  };

  const handleSaveEdit = async (userId) => {
    if (!editDraft) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const payload = {
        email: editDraft.email.trim() || null,
        role: editDraft.role,
        program:
          editDraft.role === "gdct" || editDraft.role === "dpct" ? editDraft.program.trim() || null : null,
        teacherId: editDraft.role === "resident" ? Number(editDraft.teacherId) : null,
      };
      if (editDraft.password) {
        payload.password = editDraft.password;
      }
      const res = await updateUserAccount(userId, payload);
      setUsers((prev) => prev.map((u) => (u.id === userId ? res.user : u)));
      setEditingId(null);
      setEditDraft(null);
      setNotice(`Đã cập nhật quyền cho tài khoản ${res.user.username}.`);
      log?.(`Cập nhật phân quyền tài khoản ${res.user.username} -> ${res.user.role}.`, "success");
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleToggleActive = async (u) => {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const res = await updateUserAccount(u.id, { isActive: !u.isActive });
      setUsers((prev) => prev.map((row) => (row.id === u.id ? res.user : row)));
      setNotice(
        res.user.isActive
          ? `Đã kích hoạt lại tài khoản ${res.user.username}.`
          : `Đã vô hiệu hóa tài khoản ${res.user.username} và thu hồi phiên đăng nhập.`,
      );
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="mx-auto max-w-5xl space-y-4 pb-8">
      {error && (
        <Notice tone="red" icon={AlertTriangle}>
          {error}
        </Notice>
      )}
      {notice && (
        <Notice tone="emerald" icon={CheckCircle2}>
          {notice}
        </Notice>
      )}

      <Panel
        title="Tạo tài khoản VJU & gán vai trò"
        description="Hỗ trợ đăng nhập bằng tên tài khoản hoặc email VJU (@vju.ac.vn / @st.vju.ac.vn). Mật khẩu tối thiểu 12 ký tự."
      >
        <form className="space-y-3" onSubmit={handleCreate}>
          <div className="grid gap-3 md:grid-cols-2">
            <FormRow label="Tên đăng nhập" required>
              {(id) => (
                <Input
                  id={id}
                  required
                  placeholder="vd: gdct.cse hoặc ten@vju.ac.vn"
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                />
              )}
            </FormRow>
            <FormRow label="Email VJU" hint="Tuỳ chọn, thuộc @vju.ac.vn hoặc @st.vju.ac.vn">
              {(id) => (
                <Input
                  id={id}
                  type="email"
                  placeholder="ten@vju.ac.vn"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                />
              )}
            </FormRow>
            <FormRow label="Mật khẩu" required hint="Ít nhất 12 ký tự">
              {(id) => (
                <Input
                  id={id}
                  type="password"
                  required
                  minLength={12}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                />
              )}
            </FormRow>
            <FormRow label="Vai trò" required>
              {(id) => (
                <NativeSelect id={id} value={role} onChange={(e) => setRole(e.target.value)}>
                  {ROLE_OPTIONS.map((opt) => (
                    <option key={opt.value} value={opt.value}>
                      {opt.label} ({opt.value})
                    </option>
                  ))}
                </NativeSelect>
              )}
            </FormRow>

            {(role === "gdct" || role === "dpct") && (
              <FormRow
                label={role === "gdct" ? "Chương trình đào tạo (GĐCT)" : "Chương trình đào tạo (ĐPCT, tuỳ chọn)"}
                required={role === "gdct"}
              >
                {(id) => (
                  <>
                    <Input
                      id={id}
                      required={role === "gdct"}
                      list="vju-program-options"
                      placeholder="vd: BCSE, FTH, MJM"
                      value={program}
                      onChange={(e) => setProgram(e.target.value)}
                    />
                    <datalist id="vju-program-options">
                      {availablePrograms.map((p) => (
                        <option key={p} value={p} />
                      ))}
                    </datalist>
                  </>
                )}
              </FormRow>
            )}

            {role === "resident" && (
              <FormRow label="Mã giảng viên cơ hữu" required>
                {(id) =>
                  residentTeachers.length > 0 ? (
                    <NativeSelect
                      id={id}
                      required
                      value={teacherId}
                      onChange={(e) => setTeacherId(e.target.value)}
                    >
                      <option value="">-- Chọn giảng viên --</option>
                      {residentTeachers.map((t) => (
                        <option key={t.id} value={t.id}>
                          #{t.id} · {t.name}
                        </option>
                      ))}
                    </NativeSelect>
                  ) : (
                    <Input
                      id={id}
                      type="number"
                      min={1}
                      required
                      placeholder="Nhập ID giảng viên (> 0)"
                      value={teacherId}
                      onChange={(e) => setTeacherId(e.target.value)}
                    />
                  )
                }
              </FormRow>
            )}
          </div>

          <div className="flex justify-end">
            <Button type="submit" size="sm" disabled={busy}>
              <UserPlus className="size-4" />
              {busy ? "Đang tạo..." : "Tạo tài khoản"}
            </Button>
          </div>
        </form>
      </Panel>

      <Panel
        title="Danh sách tài khoản & phân quyền"
        description="Phân quyền thực thi trực tiếp trên backend API (GĐCT giới hạn theo CTĐT, ĐPCT không xếp lịch, GV cơ hữu tự khai giờ rảnh)."
      >
        {loading ? (
          <p className="text-muted-foreground py-4 text-center text-sm">Đang tải danh sách...</p>
        ) : (
          <div className="overflow-x-auto">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Tài khoản / Email VJU</TableHead>
                  <TableHead>Vai trò</TableHead>
                  <TableHead>Phạm vi (CTĐT / GV)</TableHead>
                  <TableHead>Trạng thái</TableHead>
                  <TableHead className="text-right">Thao tác</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {users.map((u) => {
                  const isSelf = currentUser && u.id === currentUser.id;
                  const isEditing = editingId === u.id;
                  return (
                    <TableRow key={u.id}>
                      <TableCell>
                        <div className="font-medium">
                          {u.username} {isSelf && <Badge variant="outline">Bạn</Badge>}
                        </div>
                        {isEditing ? (
                          <Input
                            className="mt-1 h-8 text-xs"
                            placeholder="Email @vju.ac.vn"
                            value={editDraft.email}
                            onChange={(e) =>
                              setEditDraft((d) => ({ ...d, email: e.target.value }))
                            }
                          />
                        ) : (
                          u.email && <p className="text-muted-foreground text-xs">{u.email}</p>
                        )}
                      </TableCell>
                      <TableCell>
                        {isEditing ? (
                          <NativeSelect
                            className="h-8 text-xs"
                            value={editDraft.role}
                            onChange={(e) =>
                              setEditDraft((d) => ({ ...d, role: e.target.value }))
                            }
                          >
                            {ROLE_OPTIONS.map((opt) => (
                              <option key={opt.value} value={opt.value}>
                                {opt.label}
                              </option>
                            ))}
                          </NativeSelect>
                        ) : (
                          <Badge variant="secondary">{u.roleLabel}</Badge>
                        )}
                      </TableCell>
                      <TableCell>
                        {isEditing ? (
                          <div className="space-y-1">
                            {(editDraft.role === "gdct" || editDraft.role === "dpct") && (
                              <Input
                                className="h-8 text-xs"
                                placeholder="Mã CTĐT"
                                value={editDraft.program}
                                onChange={(e) =>
                                  setEditDraft((d) => ({ ...d, program: e.target.value }))
                                }
                              />
                            )}
                            {editDraft.role === "resident" && (
                              <Input
                                className="h-8 text-xs"
                                type="number"
                                min={1}
                                placeholder="ID giảng viên"
                                value={editDraft.teacherId}
                                onChange={(e) =>
                                  setEditDraft((d) => ({ ...d, teacherId: e.target.value }))
                                }
                              />
                            )}
                            <Input
                              className="h-8 text-xs"
                              type="password"
                              placeholder="Đặt lại mật khẩu (nếu cần)"
                              value={editDraft.password}
                              onChange={(e) =>
                                setEditDraft((d) => ({ ...d, password: e.target.value }))
                              }
                            />
                          </div>
                        ) : u.program ? (
                          `CTĐT: ${u.program}`
                        ) : u.teacherId ? (
                          `GV #${u.teacherId}`
                        ) : (
                          "—"
                        )}
                      </TableCell>
                      <TableCell>
                        <Badge variant={u.isActive ? "secondary" : "destructive"}>
                          {u.isActive ? "Hoạt động" : "Đã khóa"}
                        </Badge>
                      </TableCell>
                      <TableCell className="text-right">
                        <div className="flex justify-end gap-1.5">
                          {isEditing ? (
                            <>
                              <Button
                                type="button"
                                size="sm"
                                disabled={busy}
                                onClick={() => handleSaveEdit(u.id)}
                              >
                                Lưu
                              </Button>
                              <Button
                                type="button"
                                size="sm"
                                variant="ghost"
                                onClick={() => {
                                  setEditingId(null);
                                  setEditDraft(null);
                                }}
                              >
                                Hủy
                              </Button>
                            </>
                          ) : (
                            <>
                              <Button
                                type="button"
                                size="sm"
                                variant="outline"
                                disabled={busy || isSelf}
                                onClick={() => startEdit(u)}
                              >
                                Sửa quyền
                              </Button>
                              <Button
                                type="button"
                                size="sm"
                                variant={u.isActive ? "destructive" : "outline"}
                                disabled={busy || isSelf}
                                onClick={() => handleToggleActive(u)}
                              >
                                {u.isActive ? "Khóa" : "Mở khóa"}
                              </Button>
                            </>
                          )}
                        </div>
                      </TableCell>
                    </TableRow>
                  );
                })}
              </TableBody>
            </Table>
          </div>
        )}
      </Panel>
    </div>
  );
}
