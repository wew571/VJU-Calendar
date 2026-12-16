import { CalendarDays, TriangleAlert } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { ThemeSwitcher } from "@/components/layout/theme-switcher";
import { useState } from "react";

export default function LoginScreen({ onLogin }) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const submit = async (event) => {
    event.preventDefault();
    setError("");
    setLoading(true);
    try {
      await onLogin({ username, password });
    } catch (loginError) {
      setError(loginError.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="liquid-role-canvas relative flex min-h-dvh items-center justify-center p-4">
      <ThemeSwitcher className="absolute top-3 right-3" />
      <div className="w-full max-w-sm">
        {/* Thương hiệu */}
        <div className="mb-6 flex flex-col items-center gap-2 text-center">
          <span className="glass-brand-mark flex size-12 items-center justify-center rounded-xl text-sm font-bold tracking-tight text-white">
            <CalendarDays className="size-6" />
          </span>
          <div>
            <p className="text-foreground text-lg font-semibold">Xếp thời khoá biểu</p>
            <p className="text-muted-foreground text-sm">Phòng Đào tạo</p>
          </div>
        </div>

        {/* Thẻ đăng nhập */}
        <div className="glass-hero-card rounded-2xl border p-6">
          <h1 className="text-lg font-semibold">Đăng nhập</h1>
          <p className="text-muted-foreground mt-1 text-sm">
            Đăng nhập bằng tài khoản VJU (<code>@vju.ac.vn</code> / <code>@st.vju.ac.vn</code>) hoặc tên đăng nhập được cấp.
          </p>

          <form className="mt-5 space-y-4" onSubmit={submit}>
            <label className="block space-y-2 text-sm font-medium" htmlFor="login-username">
              Tên đăng nhập
              <Input
                autoComplete="username"
                id="login-username"
                name="username"
                onChange={(event) => setUsername(event.target.value)}
                placeholder="Tên tài khoản hoặc email @vju.ac.vn"
                required
                value={username}
              />
            </label>
            <label className="block space-y-2 text-sm font-medium" htmlFor="login-password">
              Mật khẩu
              <Input
                autoComplete="current-password"
                id="login-password"
                name="password"
                onChange={(event) => setPassword(event.target.value)}
                required
                type="password"
                value={password}
              />
            </label>
            {error && <p role="alert" className="text-destructive text-sm">{error}</p>}
            <Button className="w-full" disabled={loading} type="submit">
              {loading ? "Đang đăng nhập..." : "Đăng nhập"}
            </Button>
          </form>

          <p className="bg-muted/60 text-muted-foreground mt-4 flex items-start gap-1.5 rounded-md p-2 text-xs">
            <TriangleAlert className="mt-px size-3.5 shrink-0" />
            <span>
              Vai trò và quyền thao tác được gán cho tài khoản bởi quản trị viên.
            </span>
          </p>
        </div>
      </div>
    </div>
  );
}
