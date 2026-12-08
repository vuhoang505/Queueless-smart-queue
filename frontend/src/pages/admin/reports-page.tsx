import { useEffect, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Download, FileSpreadsheet } from "lucide-react";
import { Area, AreaChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { adminApi } from "@/services/endpoints";
import { PageHeading } from "@/components/admin/page-heading";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Select } from "@/components/ui/input";
import { ErrorState, PageLoader } from "@/components/ui/feedback";
import { toast } from "@/stores/toast";
import { useAuthStore } from "@/stores/auth";

export function ReportsPage() {
  const [range, setRange] = useState("30d");
  const [branchId, setBranchId] = useState("");
  const branchLimited = useAuthStore((state) => {
    const roles = state.user?.roles ?? [];
    return roles.includes("branch_manager") && !roles.includes("organization_admin") && !roles.includes("super_admin");
  });
  const branches = useQuery({ queryKey: ["admin-branches"], queryFn: adminApi.branches });
  useEffect(() => { if (branchLimited && !branchId && branches.data?.items[0]) setBranchId(branches.data.items[0].id); }, [branchLimited, branchId, branches.data]);
  const report = useQuery({ queryKey: ["admin-report", range, branchId], queryFn: () => adminApi.metrics(branchId || undefined, range) });
  const download = useMutation({ mutationFn: (format: "csv" | "xlsx") => adminApi.exportReport(format, range, branchId || undefined), onSuccess: ({ blob, filename }) => { const url = URL.createObjectURL(blob); const link = document.createElement("a"); link.href = url; link.download = filename || `queueless-report.${blob.type.includes("sheet") ? "xlsx" : "csv"}`; link.click(); URL.revokeObjectURL(url); toast({ type: "success", title: "Đã tải báo cáo" }); }, onError: (error: Error) => toast({ type: "error", title: "Không thể tải báo cáo", description: error.message }) });
  if (report.isLoading) return <PageLoader />;
  if (report.isError) return <ErrorState error={report.error} />;
  return <div><PageHeading eyebrow="PHÂN TÍCH DỮ LIỆU" title="Báo cáo" description="Thống kê dựa trên dữ liệu vé và sự kiện đã lưu trong cơ sở dữ liệu." actions={<><Select className="w-44" value={branchId} onChange={(e) => setBranchId(e.target.value)}>{!branchLimited && <option value="">Tất cả chi nhánh</option>}{branches.data?.items.map((branch) => <option key={branch.id} value={branch.id}>{branch.name}</option>)}</Select><Select className="w-32" value={range} onChange={(e) => setRange(e.target.value)}><option value="7d">7 ngày</option><option value="30d">30 ngày</option><option value="90d">90 ngày</option></Select></>} /><Card className="mt-7"><CardHeader><div className="flex flex-wrap items-center justify-between gap-3"><CardTitle>Thời gian chờ & lượt phục vụ</CardTitle><div className="flex gap-2"><Button size="sm" variant="outline" loading={download.isPending} disabled={branchLimited && !branchId} onClick={() => download.mutate("csv")}><Download className="size-4" />CSV</Button><Button size="sm" variant="outline" loading={download.isPending} disabled={branchLimited && !branchId} onClick={() => download.mutate("xlsx")}><FileSpreadsheet className="size-4" />Excel</Button></div></div></CardHeader><CardContent><div className="h-[420px]"><ResponsiveContainer width="100%" height="100%"><AreaChart data={report.data?.trend}><CartesianGrid strokeDasharray="3 3" opacity={.2}/><XAxis dataKey="label"/><YAxis/><Tooltip contentStyle={{ borderRadius: 12, background: "hsl(var(--card))" }}/><Legend/><Area type="monotone" dataKey="completed" name="Hoàn thành" stroke="#06b6d4" fill="#06b6d4" fillOpacity={.12}/><Area type="monotone" dataKey="average_wait_minutes" name="Chờ TB (phút)" stroke="#8b5cf6" fill="#8b5cf6" fillOpacity={.12}/></AreaChart></ResponsiveContainer></div></CardContent></Card></div>;
}
