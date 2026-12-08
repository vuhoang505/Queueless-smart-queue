import { useState } from "react";
import { Link, NavLink, Outlet, useNavigate } from "react-router-dom";
import { BarChart3, Building2, ClipboardList, KeyRound, LayoutDashboard, LogOut, Menu, Monitor, QrCode, Settings, Users, X } from "lucide-react";
import { Brand } from "@/components/brand";
import { ThemeToggle } from "@/components/theme-toggle";
import { Button } from "@/components/ui/button";
import { useAuthStore } from "@/stores/auth";
import { authApi } from "@/services/endpoints";
import { cn } from "@/lib/utils";

const links = [
  { to: "/admin", label: "Tổng quan", icon: LayoutDashboard },
  { to: "/admin/hang-cho", label: "Hàng chờ và lịch sử", icon: ClipboardList },
  { to: "/admin/chi-nhanh", label: "Chi nhánh", icon: Building2 },
  { to: "/admin/to-chuc", label: "Tổ chức", icon: Building2 },
  { to: "/admin/dich-vu", label: "Dịch vụ & quầy", icon: ClipboardList },
  { to: "/admin/nhan-vien", label: "Nhân viên", icon: Users },
  { to: "/admin/bao-cao", label: "Báo cáo", icon: BarChart3 },
  { to: "/admin/audit", label: "Nhật ký", icon: Monitor },
  { to: "/admin/ma-qr", label: "Mã QR", icon: QrCode },
  { to: "/admin/cai-dat", label: "Cài đặt", icon: Settings },
];

export function AppShell({ staff = false }: { staff?: boolean }) {
  const [open, setOpen] = useState(false);
  const { user, refreshToken, clearSession } = useAuthStore();
  const navigate = useNavigate();
  const signOut = async () => { try { if (refreshToken) await authApi.logout(refreshToken); } finally { clearSession(); navigate("/dang-nhap"); } };
  const staffLayout = staff || !user?.roles.some((role) => role !== "staff");
  const navLinks = staffLayout
    ? [{ to: "/nhan-vien", label: "Điều hành quầy", icon: Monitor }, { to: "/nhan-vien/lich-su", label: "Lịch sử", icon: ClipboardList }]
    : links.filter((item) => {
      if (item.to === "/admin/to-chuc") return user?.roles.includes("super_admin");
      if (item.to === "/admin/nhan-vien") return user?.roles.some((role) => role === "organization_admin" || role === "super_admin");
      return true;
    });
  navLinks.push({ to: "/tai-khoan", label: "Đổi mật khẩu", icon: KeyRound });
  return <div className="min-h-screen bg-muted/20"><header className="sticky top-0 z-40 flex h-16 items-center border-b bg-background/85 px-4 backdrop-blur-xl lg:hidden"><Button variant="ghost" size="icon" onClick={() => setOpen(true)} aria-label="Mở menu"><Menu /></Button><Brand className="ml-2" /><div className="ml-auto"><ThemeToggle /></div></header>{open && <button className="fixed inset-0 z-40 bg-black/50 lg:hidden" onClick={() => setOpen(false)} aria-label="Đóng menu" />}
    <aside className={cn("fixed inset-y-0 left-0 z-50 flex w-72 -translate-x-full flex-col border-r bg-background p-4 transition-transform lg:translate-x-0", open && "translate-x-0")}><div className="flex h-12 items-center justify-between"><Brand /><Button variant="ghost" size="icon" className="lg:hidden" onClick={() => setOpen(false)} aria-label="Đóng menu"><X /></Button></div><nav className="mt-7 flex flex-1 flex-col gap-1">{navLinks.map(({ to, label, icon: Icon }) => <NavLink end={to === "/admin" || to === "/nhan-vien"} key={to} to={to} onClick={() => setOpen(false)} className={({ isActive }) => cn("flex min-h-11 items-center gap-3 rounded-xl px-3 text-sm font-semibold text-muted-foreground hover:bg-muted hover:text-foreground", isActive && "bg-primary/10 text-primary")}><Icon className="size-5" />{label}</NavLink>)}</nav><div className="rounded-2xl border bg-card p-3"><p className="truncate text-sm font-semibold">{user?.full_name}</p><p className="truncate text-xs text-muted-foreground">{user?.email}</p><Button variant="ghost" className="mt-2 w-full justify-start text-muted-foreground" onClick={signOut}><LogOut className="size-4" />Đăng xuất</Button></div></aside>
    <div className="lg:pl-72"><header className="hidden h-16 items-center justify-end border-b bg-background/75 px-8 backdrop-blur lg:flex"><Link to="/" className="mr-3 text-sm text-muted-foreground hover:text-foreground">Cổng khách hàng</Link><ThemeToggle /></header><main className="p-4 sm:p-6 lg:p-8"><Outlet /></main></div></div>;
}
