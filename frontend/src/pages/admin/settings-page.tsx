import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BellRing, CalendarDays, Clock3, Plus, Save, Settings2, ShieldAlert } from "lucide-react";
import { adminApi } from "@/services/endpoints";
import type { BusinessHour, QueueSettings } from "@/types/api";
import { PageHeading } from "@/components/admin/page-heading";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input, Select } from "@/components/ui/input";
import { EmptyState, ErrorState, PageLoader } from "@/components/ui/feedback";
import { toast } from "@/stores/toast";

const weekdayNames = ["Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Sáu", "Thứ Bảy", "Chủ Nhật"];

function completeHours(branchId: string, values: BusinessHour[]) {
  return weekdayNames.map((_, weekday) => values.find((item) => item.weekday === weekday) ?? {
    branch_id: branchId,
    weekday,
    open_time: "08:00",
    close_time: "17:00",
    closed: weekday > 4,
  });
}

export function SettingsPage() {
  const client = useQueryClient();
  const [branchId, setBranchId] = useState("");
  const [form, setForm] = useState<Partial<QueueSettings>>({});
  const [hoursForm, setHoursForm] = useState<BusinessHour[]>([]);
  const [holidayDate, setHolidayDate] = useState("");
  const [holidayName, setHolidayName] = useState("");
  const branches = useQuery({ queryKey: ["admin-branches"], queryFn: adminApi.branches });
  useEffect(() => { if (!branchId && branches.data?.items[0]) setBranchId(branches.data.items[0].id); }, [branchId, branches.data]);
  const settings = useQuery({ queryKey: ["queue-settings", branchId], queryFn: () => adminApi.settings(branchId), enabled: !!branchId });
  const hours = useQuery({ queryKey: ["business-hours", branchId], queryFn: () => adminApi.businessHours(branchId), enabled: !!branchId });
  const holidays = useQuery({ queryKey: ["holidays", branchId], queryFn: () => adminApi.holidays(branchId), enabled: !!branchId });
  useEffect(() => { if (settings.data) setForm(settings.data); }, [settings.data]);
  useEffect(() => { if (branchId && hours.data) setHoursForm(completeHours(branchId, hours.data)); }, [branchId, hours.data]);
  const save = useMutation({ mutationFn: () => adminApi.updateSettings(branchId, form), onSuccess: () => { toast({ type: "success", title: "Đã lưu chính sách" }); void client.invalidateQueries({ queryKey: ["queue-settings", branchId] }); } });
  const saveHours = useMutation({ mutationFn: () => adminApi.updateBusinessHours(branchId, hoursForm), onSuccess: (data) => { setHoursForm(completeHours(branchId, data)); toast({ type: "success", title: "Đã lưu giờ làm việc" }); void client.invalidateQueries({ queryKey: ["business-hours", branchId] }); } });
  const createHoliday = useMutation({ mutationFn: () => adminApi.createHoliday(branchId, { date: holidayDate, name: holidayName, closed: true }), onSuccess: () => { setHolidayDate(""); setHolidayName(""); toast({ type: "success", title: "Đã thêm ngày nghỉ" }); void client.invalidateQueries({ queryKey: ["holidays", branchId] }); } });

  if (branches.isLoading) return <PageLoader />;
  if (branches.isError) return <ErrorState error={branches.error} />;
  if (!branches.data?.items.length) return <EmptyState title="Chưa có chi nhánh" description="Hãy tạo chi nhánh trước khi cấu hình vận hành." />;
  return <div>
    <PageHeading eyebrow="CHÍNH SÁCH VẬN HÀNH" title="Cài đặt" description="Giới hạn vé, thông báo, giờ làm việc và ngày nghỉ theo từng chi nhánh." actions={<Select className="w-52" value={branchId} onChange={(event) => setBranchId(event.target.value)}>{branches.data.items.map((branch) => <option key={branch.id} value={branch.id}>{branch.name}</option>)}</Select>} />
    {settings.isLoading || hours.isLoading ? <PageLoader /> : settings.isError || hours.isError ? <ErrorState error={settings.error ?? hours.error} /> : <div className="mt-7 grid gap-5 lg:grid-cols-2">
      <Card><CardHeader><CardTitle className="flex items-center gap-2"><Settings2 className="size-5 text-primary" />Quy tắc hàng chờ</CardTitle></CardHeader><CardContent className="space-y-5"><label className="block text-sm font-semibold">Giới hạn vé mỗi ngày<Input className="mt-2" type="number" min={1} placeholder="Không giới hạn" value={form.daily_ticket_limit ?? ""} onChange={(event) => setForm({ ...form, daily_ticket_limit: event.target.value ? Number(event.target.value) : null })} /></label><label className="block text-sm font-semibold">Cho phép hủy trước khi đến lượt (phút)<Input className="mt-2" type="number" min={0} value={form.cancellation_cutoff_minutes ?? 0} onChange={(event) => setForm({ ...form, cancellation_cutoff_minutes: Number(event.target.value) })} /></label><label className="block text-sm font-semibold">Giờ bắt đầu ngày nghiệp vụ<Input className="mt-2" type="time" value={(form.queue_day_rollover ?? "00:00").slice(0, 5)} onChange={(event) => setForm({ ...form, queue_day_rollover: event.target.value || "00:00" })} /></label><label className="flex items-center justify-between gap-4 rounded-xl border p-4"><span><strong className="block text-sm">Bật chính sách ưu tiên</strong><span className="text-xs text-muted-foreground">Áp dụng mức ưu tiên của dịch vụ cho vé mới</span></span><input type="checkbox" className="size-5 accent-indigo-600" checked={!!form.priority_enabled} onChange={(event) => setForm({ ...form, priority_enabled: event.target.checked })} /></label></CardContent></Card>
      <Card><CardHeader><CardTitle className="flex items-center gap-2"><BellRing className="size-5 text-cyan-500" />Thông báo</CardTitle></CardHeader><CardContent className="space-y-5"><label className="block text-sm font-semibold">Báo trước khi còn số lượt<Input className="mt-2" type="number" min={1} max={20} value={form.near_turn_threshold ?? 3} onChange={(event) => setForm({ ...form, near_turn_threshold: Number(event.target.value) })} /></label><label className="flex items-center justify-between gap-4 rounded-xl border p-4"><span><strong className="block text-sm">Gửi thông báo gần lượt</strong><span className="text-xs text-muted-foreground">Thông báo web/push khi người dùng đã cấp quyền</span></span><input type="checkbox" className="size-5 accent-indigo-600" checked={!!form.notification_enabled} onChange={(event) => setForm({ ...form, notification_enabled: event.target.checked })} /></label><div className="flex gap-3 rounded-xl bg-amber-500/10 p-4 text-sm text-amber-700 dark:text-amber-300"><ShieldAlert className="size-5 shrink-0" /><p>Web Push cần gateway được cấu hình và quyền từ trình duyệt.</p></div></CardContent></Card>
      <div className="lg:col-span-2"><Button size="lg" loading={save.isPending} onClick={() => save.mutate()}><Save className="size-5" />Lưu chính sách</Button>{save.isError && <p className="mt-2 text-sm text-red-600">{save.error.message}</p>}</div>
      <Card className="lg:col-span-2"><CardHeader><CardTitle className="flex items-center gap-2"><Clock3 className="size-5 text-primary" />Giờ làm việc</CardTitle></CardHeader><CardContent><div className="space-y-3">{hoursForm.map((item, index) => <div className="grid items-center gap-3 rounded-xl border p-3 sm:grid-cols-[120px_1fr_1fr_auto]" key={item.weekday}><strong className="text-sm">{weekdayNames[item.weekday]}</strong><Input aria-label={`Giờ mở ${weekdayNames[item.weekday]}`} type="time" disabled={item.closed} value={item.open_time ?? "08:00"} onChange={(event) => setHoursForm((values) => values.map((value, position) => position === index ? { ...value, open_time: event.target.value } : value))} /><Input aria-label={`Giờ đóng ${weekdayNames[item.weekday]}`} type="time" disabled={item.closed} value={item.close_time ?? "17:00"} onChange={(event) => setHoursForm((values) => values.map((value, position) => position === index ? { ...value, close_time: event.target.value } : value))} /><label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={item.closed} onChange={(event) => setHoursForm((values) => values.map((value, position) => position === index ? { ...value, closed: event.target.checked } : value))} />Nghỉ</label></div>)}</div><Button className="mt-5" loading={saveHours.isPending} onClick={() => saveHours.mutate()}><Save className="size-4" />Lưu giờ làm việc</Button>{saveHours.isError && <p className="mt-2 text-sm text-red-600">{saveHours.error.message}</p>}</CardContent></Card>
      <Card className="lg:col-span-2"><CardHeader><CardTitle className="flex items-center gap-2"><CalendarDays className="size-5 text-cyan-500" />Ngày nghỉ</CardTitle></CardHeader><CardContent><form className="grid gap-3 sm:grid-cols-[180px_1fr_auto]" onSubmit={(event) => { event.preventDefault(); createHoliday.mutate(); }}><Input aria-label="Ngày nghỉ" type="date" required value={holidayDate} onChange={(event) => setHolidayDate(event.target.value)} /><Input aria-label="Tên ngày nghỉ" required minLength={2} value={holidayName} onChange={(event) => setHolidayName(event.target.value)} placeholder="Tên ngày nghỉ" /><Button type="submit" loading={createHoliday.isPending}><Plus className="size-4" />Thêm</Button></form>{createHoliday.isError && <p className="mt-2 text-sm text-red-600">{createHoliday.error.message}</p>}<div className="mt-5 divide-y">{holidays.data?.map((item) => <div className="flex items-center justify-between gap-4 py-3" key={item.id}><div><p className="font-semibold">{item.name}</p><p className="text-sm text-muted-foreground">{new Date(`${item.date}T00:00:00`).toLocaleDateString("vi-VN")}</p></div><span className="rounded-full bg-amber-500/10 px-3 py-1 text-xs font-semibold text-amber-700">Nghỉ cả ngày</span></div>)}{!holidays.data?.length && <p className="py-5 text-center text-sm text-muted-foreground">Chưa cấu hình ngày nghỉ.</p>}</div></CardContent></Card>
    </div>}
  </div>;
}
