import { Route, Routes } from "react-router-dom";
import { CustomerLayout } from "@/components/layouts/customer-layout";
import { AppShell } from "@/components/layouts/app-shell";
import { AuthGuard } from "@/components/auth-guard";
import { HomePage } from "@/pages/customer/home-page";
import { BranchPage } from "@/pages/customer/branch-page";
import { MyTicketsPage } from "@/pages/customer/my-tickets-page";
import { TicketPage } from "@/pages/customer/ticket-page";
import { LoginPage } from "@/pages/auth/login-page";
import { AccountPage } from "@/pages/auth/account-page";
import { StaffConsolePage } from "@/pages/staff/staff-console-page";
import { StaffHistoryPage } from "@/pages/staff/staff-history-page";
import { DashboardPage } from "@/pages/admin/dashboard-page";
import { BranchesPage } from "@/pages/admin/branches-page";
import { ServicesPage } from "@/pages/admin/services-page";
import { UsersPage } from "@/pages/admin/users-page";
import { ReportsPage } from "@/pages/admin/reports-page";
import { QueuePage } from "@/pages/admin/queue-page";
import { AuditPage } from "@/pages/admin/audit-page";
import { SettingsPage } from "@/pages/admin/settings-page";
import { OrganizationsPage } from "@/pages/admin/organizations-page";
import { QrPage } from "@/pages/admin/qr-page";
import { DisplayPage } from "@/pages/public/display-page";
import { NotFoundPage } from "@/pages/not-found-page";

export function App() {
  return <Routes>
    <Route element={<CustomerLayout />}><Route index element={<HomePage />} /><Route path="chi-nhanh/:branchId" element={<BranchPage />} /><Route path="ve-cua-toi" element={<MyTicketsPage />} /><Route path="ve/:ticketId" element={<TicketPage />} /></Route>
    <Route path="dang-nhap" element={<LoginPage />} />
    <Route element={<AuthGuard />}><Route element={<AppShell />}><Route path="tai-khoan" element={<AccountPage />} /></Route></Route>
    <Route path="man-hinh/:branchId" element={<DisplayPage />} />
    <Route element={<AuthGuard roles={["staff", "branch_manager", "organization_admin", "super_admin"]} />}><Route element={<AppShell staff />}><Route path="nhan-vien" element={<StaffConsolePage />} /><Route path="nhan-vien/lich-su" element={<StaffHistoryPage />} /></Route></Route>
    <Route element={<AuthGuard roles={["branch_manager", "organization_admin", "super_admin"]} />}><Route element={<AppShell />}><Route path="admin" element={<DashboardPage />} /><Route path="admin/chi-nhanh" element={<BranchesPage />} /><Route path="admin/dich-vu" element={<ServicesPage />} /><Route path="admin/bao-cao" element={<ReportsPage />} /><Route path="admin/audit" element={<AuditPage />} /><Route path="admin/cai-dat" element={<SettingsPage />} /><Route path="admin/ma-qr" element={<QrPage />} /></Route></Route>
    <Route element={<AuthGuard roles={["organization_admin", "super_admin"]} />}><Route element={<AppShell />}><Route path="admin/nhan-vien" element={<UsersPage />} /></Route></Route>
    <Route element={<AuthGuard roles={["branch_manager", "organization_admin", "super_admin"]} />}><Route element={<AppShell />}><Route path="admin/hang-cho" element={<QueuePage />} /></Route></Route>
    <Route element={<AuthGuard roles={["super_admin"]} />}><Route element={<AppShell />}><Route path="admin/to-chuc" element={<OrganizationsPage />} /></Route></Route>
    <Route path="*" element={<NotFoundPage />} />
  </Routes>;
}
