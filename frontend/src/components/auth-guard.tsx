import { Navigate, Outlet, useLocation } from "react-router-dom";
import { useAuthStore } from "@/stores/auth";
import type { Role } from "@/types/api";

export function AuthGuard({ roles }: { roles?: Role[] }) {
  const { refreshToken, user } = useAuthStore();
  const location = useLocation();
  if (!refreshToken || !user) return <Navigate to="/dang-nhap" replace state={{ from: location.pathname }} />;
  if (roles && !roles.some((role) => user.roles.includes(role))) return <Navigate to={user.roles.includes("staff") ? "/nhan-vien" : "/admin"} replace />;
  return <Outlet />;
}
