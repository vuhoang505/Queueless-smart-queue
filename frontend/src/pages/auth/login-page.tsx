import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { Eye, EyeOff, LockKeyhole, Mail } from "lucide-react";
import { Navigate, useLocation, useNavigate } from "react-router-dom";
import { Brand } from "@/components/brand";
import { ThemeToggle } from "@/components/theme-toggle";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { authApi } from "@/services/endpoints";
import { useAuthStore } from "@/stores/auth";

export function LoginPage() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const { refreshToken, user, setSession } = useAuthStore();
  const navigate = useNavigate();
  const location = useLocation();
  const login = useMutation({ mutationFn: () => authApi.login(email, password), onSuccess: (session) => {
    setSession(session);
    const requested = (location.state as { from?: string } | null)?.from;
    navigate(requested || (session.user.roles.includes("staff") && session.user.roles.length === 1 ? "/nhan-vien" : "/admin"), { replace: true });
  }});
  if (refreshToken && user) return <Navigate to={user.roles.includes("staff") && user.roles.length === 1 ? "/nhan-vien" : "/admin"} replace />;
  return <main className="grid min-h-screen lg:grid-cols-2"><section className="relative hidden overflow-hidden bg-zinc-950 p-12 text-white lg:flex lg:flex-col lg:justify-between"><div className="absolute inset-0 bg-[radial-gradient(circle_at_20%_10%,rgba(99,102,241,.45),transparent_35%),radial-gradient(circle_at_80%_70%,rgba(6,182,212,.35),transparent_35%)]" /><Brand className="relative text-white" /><div className="relative max-w-xl"><p className="text-sm font-bold tracking-widest text-cyan-300">QUEUELESS OPERATIONS</p><h1 className="mt-4 text-5xl font-extrabold leading-tight">Mỗi lượt phục vụ,<br />rõ ràng và liền mạch.</h1><p className="mt-5 text-lg leading-relaxed text-zinc-300">Điều hành hàng chờ theo thời gian thực, theo dõi hiệu suất và phục vụ khách hàng đúng lúc.</p></div><p className="relative text-sm text-zinc-400">Truy cập dành cho nhân viên được phân quyền.</p></section><section className="relative flex items-center justify-center p-4 sm:p-8"><div className="absolute right-5 top-5"><ThemeToggle /></div><Card className="w-full max-w-md p-6 shadow-xl sm:p-8"><div className="lg:hidden"><Brand /></div><div className="mt-8 lg:mt-0"><h2 className="text-3xl font-extrabold">Chào mừng trở lại</h2><p className="mt-2 text-sm text-muted-foreground">Đăng nhập để tiếp tục ca làm việc.</p></div><form className="mt-8 space-y-5" onSubmit={(event) => { event.preventDefault(); login.mutate(); }}><label className="block"><span className="mb-2 block text-sm font-semibold">Email</span><span className="relative block"><Mail className="absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" /><Input type="email" autoComplete="email" required value={email} onChange={(event) => setEmail(event.target.value)} className="pl-10" placeholder="ten@donvi.vn" /></span></label><label className="block"><span className="mb-2 block text-sm font-semibold">Mật khẩu</span><span className="relative block"><LockKeyhole className="absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" /><Input type={showPassword ? "text" : "password"} autoComplete="current-password" minLength={8} required value={password} onChange={(event) => setPassword(event.target.value)} className="pl-10 pr-10" /><button type="button" aria-label={showPassword ? "Ẩn mật khẩu" : "Hiện mật khẩu"} className="absolute right-3 top-1/2 -translate-y-1/2 text-muted-foreground" onClick={() => setShowPassword((value) => !value)}>{showPassword ? <EyeOff className="size-4" /> : <Eye className="size-4" />}</button></span></label>{login.isError && <div role="alert" className="rounded-xl bg-red-500/10 p-3 text-sm text-red-600">{login.error.message}</div>}<Button type="submit" className="w-full" size="lg" loading={login.isPending}>Đăng nhập</Button></form><p className="mt-6 text-center text-xs text-muted-foreground">Không chia sẻ thông tin đăng nhập hoặc mã xác thực.</p></Card></section></main>;
}
