import { useCallback, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BellRing, Building2, CheckCircle2, Clock3, MapPin, Radio, Star, TicketCheck, Users, WifiOff, XCircle } from "lucide-react";
import { useNavigate, useParams } from "react-router-dom";
import { publicApi } from "@/services/endpoints";
import { useTicketStore } from "@/stores/tickets";
import { useNetworkStatus } from "@/hooks/use-network";
import { useRealtime } from "@/hooks/use-realtime";
import { formatMinutes } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog";
import { Input, Textarea } from "@/components/ui/input";
import { ErrorState, PageLoader } from "@/components/ui/feedback";
import { toast } from "@/stores/toast";

const statusLabel = { waiting: "Đang chờ", calling: "Đã đến lượt", serving: "Đang phục vụ", completed: "Đã hoàn thành", skipped: "Đã bỏ qua", cancelled: "Đã hủy", expired: "Đã hết hạn", transferred: "Đã chuyển" } as const;
const vapidPublicKey = import.meta.env.VITE_VAPID_PUBLIC_KEY?.trim();

function applicationServerKey(value: string) {
  const padded = value.replace(/-/g, "+").replace(/_/g, "/").padEnd(Math.ceil(value.length / 4) * 4, "=");
  return Uint8Array.from(atob(padded), (character) => character.charCodeAt(0));
}

export function TicketPage() {
  const { ticketId = "" } = useParams();
  const navigate = useNavigate();
  const online = useNetworkStatus();
  const queryClient = useQueryClient();
  const savedToken = useTicketStore((state) => state.tokenFor(ticketId));
  const remove = useTicketStore((state) => state.remove);
  const [manualToken, setManualToken] = useState("");
  const [submittedToken, setSubmittedToken] = useState("");
  const [cancelOpen, setCancelOpen] = useState(false);
  const [feedbackOpen, setFeedbackOpen] = useState(false);
  const [rating, setRating] = useState(5);
  const [comment, setComment] = useState("");
  const [pushEnabled, setPushEnabled] = useState(false);
  const [showAccessCode, setShowAccessCode] = useState(false);
  const token = savedToken || submittedToken;
  const ticket = useQuery({ queryKey: ["ticket", ticketId, token], queryFn: () => publicApi.trackTicket(ticketId, token), enabled: !!ticketId && !!token && online, refetchInterval: online ? 60_000 : false, retry: false });
  const notifications = useQuery({ queryKey: ["ticket-notifications", ticketId, token], queryFn: () => publicApi.ticketNotifications(ticketId, token), enabled: !!ticketId && !!token && online, refetchInterval: online ? 60_000 : false });
  const getWsTicket = useCallback(async () => (await publicApi.websocketTicket(ticket.data?.branch_id ?? "")).ticket, [ticket.data?.branch_id]);
  const realtime = useRealtime({ channel: `public:branch:${ticket.data?.branch_id ?? ""}`, getTicket: getWsTicket, sinceVersion: ticket.data?.queue_version ?? 0, enabled: !!ticket.data?.branch_id && online, onEvent: (event) => {
    if (event.type === "authenticated" || event.type === "resync_required" || event.type.startsWith("ticket.") || event.type === "counter.status_changed") {
      void queryClient.invalidateQueries({ queryKey: ["ticket", ticketId] });
    }
    void queryClient.invalidateQueries({ queryKey: ["ticket-notifications", ticketId] });
  }});
  const cancel = useMutation({ mutationFn: () => publicApi.cancelTicket(ticketId, token), onSuccess: () => { setCancelOpen(false); toast({ type: "success", title: "Đã hủy vé" }); void ticket.refetch(); } });
  const feedback = useMutation({ mutationFn: () => publicApi.feedback(ticketId, token, rating, comment || undefined), onSuccess: () => { setFeedbackOpen(false); toast({ type: "success", title: "Cảm ơn đánh giá của bạn" }); } });
  const enablePush = useMutation({ mutationFn: async () => {
    if (!vapidPublicKey || !("serviceWorker" in navigator) || !("PushManager" in window) || typeof Notification === "undefined") throw new Error("Trình duyệt này chưa hỗ trợ thông báo đẩy");
    const permission = await Notification.requestPermission();
    if (permission !== "granted") throw new Error("Bạn chưa cấp quyền gửi thông báo");
    const registration = await navigator.serviceWorker.register("/sw.js");
    const subscription = await registration.pushManager.getSubscription() ?? await registration.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: applicationServerKey(vapidPublicKey) });
    await publicApi.subscribePush(ticketId, token, subscription.toJSON() as Record<string, unknown>);
  }, onSuccess: () => { setPushEnabled(true); toast({ type: "success", title: "Đã bật thông báo gần lượt" }); } });
  if (!token) return <div className="mx-auto max-w-md py-12"><Card className="p-6"><TicketCheck className="size-9 text-primary" /><h1 className="mt-4 text-2xl font-bold">Nhập mã truy cập vé</h1><p className="mt-2 text-sm text-muted-foreground">Mã này có trong liên kết hoặc thông tin vé khi bạn lấy số.</p><form onSubmit={(event) => { event.preventDefault(); setSubmittedToken(manualToken.trim()); }}><Input className="mt-5" value={manualToken} onChange={(event) => setManualToken(event.target.value)} placeholder="Mã truy cập riêng" autoComplete="off" /><Button type="submit" className="mt-3 w-full" disabled={!manualToken.trim()}>Theo dõi vé</Button></form></Card></div>;
  if (ticket.isLoading) return <PageLoader label="Đang đồng bộ vé" />;
  if (ticket.isError && !ticket.data) return <div className="mx-auto max-w-xl py-8"><ErrorState error={ticket.error} retry={() => void ticket.refetch()} /><Button className="mt-3 w-full" variant="ghost" onClick={() => { remove(ticketId); setSubmittedToken(""); setManualToken(""); }}>Nhập mã truy cập khác</Button></div>;
  const data = ticket.data;
  if (!data) return <ErrorState error={new Error("Chưa có dữ liệu vé. Hãy kết nối Internet để đồng bộ.")} />;
  const active = ["waiting", "calling", "serving", "transferred"].includes(data.status);
  return <div className="mx-auto max-w-3xl"><div className="mb-4 flex items-center justify-between"><Badge className={online ? "bg-emerald-500/10 text-emerald-600" : "bg-amber-500/10 text-amber-700"}>{online ? <Radio className="mr-1 size-3 animate-pulse" /> : <WifiOff className="mr-1 size-3" />}{online ? realtime === "connected" ? "Đang cập nhật trực tiếp" : "Đang kết nối…" : "Dữ liệu gần nhất"}</Badge><Button variant="ghost" onClick={() => navigate("/ve-cua-toi")}>Tất cả vé</Button></div><Card className="overflow-hidden shadow-glow"><div className={`h-2 ${data.status === "calling" ? "animate-pulse bg-amber-400" : "bg-gradient-to-r from-indigo-500 via-violet-500 to-cyan-400"}`} /><div className="p-6 text-center sm:p-9"><p className="text-sm font-semibold uppercase tracking-widest text-muted-foreground">Số của bạn</p><p className="my-2 text-7xl font-black tracking-tighter sm:text-8xl">{data.display_number}</p><Badge className={data.status === "calling" ? "border-amber-500/30 bg-amber-500/15 px-4 py-2 text-base text-amber-600" : "px-4 py-2 text-base"}>{statusLabel[data.status]}</Badge>{data.status === "calling" && <div className="mt-5 rounded-2xl bg-amber-500/10 p-4 text-amber-700 dark:text-amber-300"><BellRing className="mx-auto mb-2 size-7 animate-bounce" /><strong>Vui lòng đến {data.counter_name || "quầy phục vụ"}</strong></div>}</div><div className="grid border-t sm:grid-cols-2"><div className="p-5 sm:border-r"><p className="text-sm text-muted-foreground">Số người phía trước</p><p className="mt-1 flex items-center gap-2 text-2xl font-bold"><Users className="size-5 text-primary" />{data.people_ahead}</p></div><div className="border-t p-5 sm:border-t-0"><p className="text-sm text-muted-foreground">Thời gian chờ ước tính</p><p className="mt-1 flex items-center gap-2 text-2xl font-bold"><Clock3 className="size-5 text-primary" />{formatMinutes(data.estimated_wait_minutes)}</p></div></div></Card>
    {active && <Card className="mt-4 p-5">
      <h2 className="font-bold">Số đang được gọi hoặc phục vụ</h2>
      {data.current_serving?.length ? (
        <ul className="mt-3 flex flex-wrap gap-2">
          {data.current_serving.map((number, index) => <li key={`${number}-${index}`}><Badge>{number}</Badge></li>)}
        </ul>
      ) : <p className="mt-2 text-sm text-muted-foreground">Chi nhánh chưa có lượt đang phục vụ.</p>}
    </Card>}
    <div className="mt-4">
      <Button variant="outline" aria-expanded={showAccessCode} onClick={() => setShowAccessCode((shown) => !shown)}>
        {showAccessCode ? "Ẩn mã truy cập" : "Hiện mã truy cập"}
      </Button>
      {showAccessCode && (
        <label className="mt-3 block text-sm">
          Giữ riêng mã này. Người có mã có thể theo dõi hoặc hủy vé nếu đủ điều kiện.
          <Input className="mt-2 font-mono" aria-label="Mã truy cập vé" readOnly value={token} onFocus={(event) => event.target.select()} />
        </label>
      )}
    </div>
    {!!notifications.data?.length && <Card className="mt-4 p-5" aria-live="polite" aria-label="Thông báo mới về vé"><div className="flex items-center gap-2"><BellRing className="size-5 text-primary" /><h2 className="font-bold">Thông báo mới</h2></div><div className="mt-3 divide-y">{notifications.data.slice(0, 3).map((notification) => { const title = typeof notification.payload.title === "string" ? notification.payload.title : "Cập nhật vé"; const message = typeof notification.payload.message === "string" ? notification.payload.message : "Trạng thái vé của bạn vừa thay đổi."; return <div className="py-3" key={notification.id}><div className="flex items-start justify-between gap-3"><strong className="text-sm">{title}</strong><time className="shrink-0 text-xs text-muted-foreground" dateTime={notification.created_at}>{new Date(notification.created_at).toLocaleTimeString("vi-VN", { hour: "2-digit", minute: "2-digit" })}</time></div><p className="mt-1 text-sm text-muted-foreground">{message}</p></div>; })}</div></Card>}
    <div className="mt-4 grid gap-4 sm:grid-cols-2"><Card className="p-5"><p className="flex items-center gap-2 text-sm text-muted-foreground"><Building2 className="size-4" />Chi nhánh</p><p className="mt-1 font-bold">{data.branch_name || "—"}</p><p className="mt-4 flex items-center gap-2 text-sm text-muted-foreground"><MapPin className="size-4" />Dịch vụ</p><p className="mt-1 font-bold">{data.service_name || "—"}</p>{active && vapidPublicKey && <Button variant="outline" className="mt-4 w-full" disabled={pushEnabled || !online} loading={enablePush.isPending} onClick={() => enablePush.mutate()}><BellRing className="size-4" />{pushEnabled ? "Đã bật thông báo" : "Bật thông báo gần lượt"}</Button>}{enablePush.isError && <p role="alert" className="mt-2 text-sm text-red-600">{enablePush.error.message}</p>}</Card><Card className="flex flex-col justify-center p-5">{active && data.status === "waiting" ? <><p className="text-sm text-muted-foreground">Không thể tiếp tục chờ?</p><Button variant="destructive" className="mt-3" onClick={() => setCancelOpen(true)} disabled={!online}><XCircle className="size-4" />Hủy vé</Button></> : data.status === "completed" ? <><CheckCircle2 className="size-8 text-emerald-500" /><p className="mt-2 font-bold">Cảm ơn bạn đã sử dụng dịch vụ</p><Button variant="outline" className="mt-3" onClick={() => setFeedbackOpen(true)}><Star className="size-4" />Gửi đánh giá</Button></> : <p className="text-sm text-muted-foreground">Vé không còn thao tác khả dụng.</p>}</Card></div>
    <Dialog open={cancelOpen} onOpenChange={setCancelOpen}><DialogContent><DialogTitle>Hủy vé {data.display_number}?</DialogTitle><DialogDescription>Thao tác này không thể hoàn tác. Vị trí hiện tại trong hàng chờ sẽ được trả lại.</DialogDescription>{cancel.isError && <p className="mt-4 text-sm text-red-600">{cancel.error.message}</p>}<div className="mt-6 flex justify-end gap-2"><Button variant="outline" onClick={() => setCancelOpen(false)}>Giữ vé</Button><Button variant="destructive" loading={cancel.isPending} onClick={() => cancel.mutate()}>Xác nhận hủy</Button></div></DialogContent></Dialog>
    <Dialog open={feedbackOpen} onOpenChange={setFeedbackOpen}><DialogContent><DialogTitle>Đánh giá trải nghiệm</DialogTitle><DialogDescription>Phản hồi giúp chi nhánh phục vụ tốt hơn.</DialogDescription><div className="my-5 flex justify-center gap-2">{[1,2,3,4,5].map((value) => <button type="button" key={value} aria-label={`${value} sao`} onClick={() => setRating(value)}><Star className={`size-8 ${value <= rating ? "fill-amber-400 text-amber-400" : "text-muted"}`} /></button>)}</div><Textarea value={comment} maxLength={1000} onChange={(event) => setComment(event.target.value)} placeholder="Chia sẻ thêm (không bắt buộc)" />{feedback.isError && <p role="alert" className="mt-3 text-sm text-red-600">{feedback.error.message}</p>}<Button className="mt-4 w-full" loading={feedback.isPending} onClick={() => feedback.mutate()}>Gửi đánh giá</Button></DialogContent></Dialog>
    {!active && <Button variant="ghost" className="mt-5 text-muted-foreground" onClick={() => { remove(ticketId); navigate("/ve-cua-toi"); }}>Xóa vé khỏi thiết bị</Button>}</div>;
}
