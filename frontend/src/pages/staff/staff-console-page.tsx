import { useCallback, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  BellRing,
  CheckCircle2,
  CirclePause,
  Clock3,
  Forward,
  LogOut,
  Megaphone,
  Play,
  Radio,
  RotateCcw,
  SkipForward,
  Undo2,
  Users,
} from "lucide-react";
import { publicApi, staffApi } from "@/services/endpoints";
import { newIdempotencyKey } from "@/lib/utils";
import { useRealtime } from "@/hooks/use-realtime";
import { useAuthStore } from "@/stores/auth";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Select } from "@/components/ui/input";
import { EmptyState, ErrorState, PageLoader, Skeleton } from "@/components/ui/feedback";
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog";
import { toast } from "@/stores/toast";
import type { TicketSummary } from "@/types/api";

type StaffAction = "recall" | "start" | "complete" | "skip" | "requeue";

export function StaffConsolePage() {
  const client = useQueryClient();
  const accessToken = useAuthStore((state) => state.accessToken);
  const [branchId, setBranchId] = useState("");
  const [counterId, setCounterId] = useState("");
  const [endOpen, setEndOpen] = useState(false);
  const [transferTicket, setTransferTicket] = useState<TicketSummary>();
  const [transferService, setTransferService] = useState("");

  const session = useQuery({
    queryKey: ["staff-session"],
    queryFn: staffApi.currentSession,
    refetchOnWindowFocus: true,
  });
  const branches = useQuery({
    queryKey: ["staff-branches"],
    queryFn: staffApi.branches,
    enabled: !session.data,
  });
  const activeBranchId = session.data?.branch_id || branchId;
  const counters = useQuery({
    queryKey: ["staff-counters", activeBranchId],
    queryFn: () => staffApi.counters(activeBranchId),
    enabled: !!activeBranchId,
  });
  const queue = useQuery({
    queryKey: ["staff-queue", session.data?.branch_id],
    queryFn: () => staffApi.queue(session.data!.branch_id),
    enabled: !!session.data,
    refetchInterval: 30_000,
  });
  const performance = useQuery({
    queryKey: ["staff-performance", session.data?.id],
    queryFn: staffApi.performance,
    enabled: !!session.data,
    refetchInterval: 60_000,
  });
  const transferServices = useQuery({
    queryKey: ["public-services", activeBranchId],
    queryFn: () => publicApi.services(activeBranchId),
    enabled: !!transferTicket && !!activeBranchId,
  });

  const refresh = useCallback(() => {
    void client.invalidateQueries({ queryKey: ["staff-session"] });
    void client.invalidateQueries({ queryKey: ["staff-queue"] });
    void client.invalidateQueries({ queryKey: ["staff-performance"] });
    void client.invalidateQueries({ queryKey: ["staff-counters"] });
  }, [client]);
  const getStaffWsToken = useCallback(async () => {
    if (!accessToken) throw new Error("Phiên đăng nhập chưa sẵn sàng");
    return accessToken;
  }, [accessToken]);
  const realtime = useRealtime({
    channel: `staff:branch:${session.data?.branch_id ?? ""}`,
    getTicket: getStaffWsToken,
    sinceVersion: 0,
    enabled: !!session.data?.branch_id && !!accessToken,
    onEvent: refresh,
  });

  const showMutationError = (error: Error) =>
    toast({ type: "error", title: "Thao tác không thành công", description: error.message });
  const start = useMutation({
    mutationFn: () => staffApi.startSession(branchId, counterId),
    onSuccess: () => {
      toast({ type: "success", title: "Đã bắt đầu ca làm việc" });
      refresh();
    },
    onError: showMutationError,
  });
  const end = useMutation({
    mutationFn: () => staffApi.endSession(session.data!.id),
    onSuccess: () => {
      setEndOpen(false);
      toast({ type: "success", title: "Đã kết thúc ca" });
      refresh();
    },
    onError: showMutationError,
  });
  const counterStatus = useMutation({
    mutationFn: (status: "available" | "paused") => staffApi.setCounterStatus(status),
    onSuccess: () => {
      toast({ type: "success", title: "Đã cập nhật trạng thái quầy" });
      refresh();
    },
    onError: showMutationError,
  });
  const nextKey = useMemo(
    () => newIdempotencyKey(),
    [session.data?.counter.current_ticket?.id, queue.data?.length],
  );
  const next = useMutation({
    mutationFn: () => staffApi.next(session.data!.id, nextKey),
    onSuccess: (ticket) => {
      toast({ type: "success", title: `Đang gọi ${ticket.display_number}` });
      refresh();
    },
    onError: showMutationError,
  });
  const action = useMutation({
    mutationFn: ({ ticket, kind }: { ticket: TicketSummary; kind: StaffAction }) =>
      staffApi.action(ticket, kind),
    onSuccess: refresh,
    onError: showMutationError,
  });
  const transfer = useMutation({
    mutationFn: (targetCounter?: string) => staffApi.transfer(transferTicket!, targetCounter, transferService),
    onSuccess: () => {
      setTransferTicket(undefined);
      toast({ type: "success", title: "Đã chuyển vé" });
      refresh();
    },
    onError: showMutationError,
  });

  if (session.isLoading) return <PageLoader />;
  if (session.isError) {
    return <ErrorState error={session.error} retry={() => void session.refetch()} />;
  }
  if (!session.data) {
    if (branches.isError) {
      return <ErrorState error={branches.error} retry={() => void branches.refetch()} />;
    }
    return (
      <div className="mx-auto max-w-2xl">
        <div className="mb-7">
          <p className="text-sm font-semibold text-primary">CA LÀM VIỆC</p>
          <h1 className="mt-1 text-3xl font-extrabold">Chọn quầy phục vụ</h1>
          <p className="mt-2 text-muted-foreground">
            Bạn chỉ thấy các chi nhánh và quầy đã được phân quyền.
          </p>
        </div>
        <Card>
          <CardContent className="space-y-5 pt-6">
            <label className="block">
              <span className="mb-2 block text-sm font-semibold">Chi nhánh</span>
              <Select
                value={branchId}
                onChange={(event) => {
                  setBranchId(event.target.value);
                  setCounterId("");
                }}
              >
                <option value="">Chọn chi nhánh</option>
                {branches.data?.map((branch) => (
                  <option value={branch.id} key={branch.id}>{branch.name}</option>
                ))}
              </Select>
            </label>
            <label className="block">
              <span className="mb-2 block text-sm font-semibold">Quầy</span>
              <Select
                value={counterId}
                disabled={!branchId || counters.isLoading}
                onChange={(event) => setCounterId(event.target.value)}
              >
                <option value="">Chọn quầy chưa mở ca</option>
                {counters.data?.filter((counter) => counter.status === "closed").map((counter) => (
                  <option value={counter.id} key={counter.id}>{counter.name}</option>
                ))}
              </Select>
            </label>
            {counters.isError && <p role="alert" className="text-sm text-red-600">{counters.error.message}</p>}
            {start.isError && <p role="alert" className="rounded-xl bg-red-500/10 p-3 text-sm text-red-600">{start.error.message}</p>}
            <Button
              size="lg"
              className="w-full"
              disabled={!branchId || !counterId}
              loading={start.isPending}
              onClick={() => start.mutate()}
            >
              <Play className="size-5" />Bắt đầu ca
            </Button>
          </CardContent>
        </Card>
      </div>
    );
  }

  const activeCounter = session.data.counter;
  const current = activeCounter.current_ticket;
  const transferTargets = (counters.data ?? []).filter(
    (counter) =>
      counter.id !== session.data?.counter_id
      && counter.status === "open"
      && !!transferTicket
      && (counter.service_ids ?? []).includes(transferService),
  );

  return (
    <div>
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <p className="text-sm font-semibold text-primary">ĐANG TRỰC TUYẾN</p>
            <Badge className={realtime === "connected" ? "bg-emerald-500/10 text-emerald-600" : "bg-amber-500/10 text-amber-700"}>
              <Radio className="mr-1 size-3" />
              {realtime === "connected" ? "Realtime" : "Đang kết nối"}
            </Badge>
          </div>
          <h1 className="mt-1 text-3xl font-extrabold">{session.data.counter.name}</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Ca bắt đầu lúc {new Date(session.data.started_at).toLocaleTimeString("vi-VN", { hour: "2-digit", minute: "2-digit" })}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button
            variant="outline"
            disabled={!!current}
            loading={counterStatus.isPending}
            onClick={() => counterStatus.mutate(activeCounter.status === "paused" ? "available" : "paused")}
          >
            {session.data.counter.status === "paused" ? <Play className="size-4" /> : <CirclePause className="size-4" />}
            {session.data.counter.status === "paused" ? "Tiếp tục nhận khách" : "Tạm dừng nhận khách"}
          </Button>
          <Button variant="outline" onClick={() => setEndOpen(true)}>
            <LogOut className="size-4" />Kết thúc ca
          </Button>
        </div>
      </div>

      <div className="mt-7 grid gap-5 xl:grid-cols-[1.4fr_.6fr]">
        <Card className="overflow-hidden">
          <div className="h-2 bg-gradient-to-r from-indigo-500 to-cyan-400" />
          <CardHeader>
            <div className="flex items-center justify-between">
              <CardTitle>Đang phục vụ</CardTitle>
              <Badge className={session.data.counter.status === "paused" ? "bg-amber-500/10 text-amber-700" : "bg-emerald-500/10 text-emerald-600"}>
                <span className="mr-1.5 size-2 rounded-full bg-current" />
                {session.data.counter.status === "paused" ? "Đang tạm dừng" : "Quầy mở"}
              </Badge>
            </div>
          </CardHeader>
          <CardContent>
            {current ? (
              <div className="text-center">
                <p className="mt-3 text-8xl font-black tracking-tighter">{current.display_number}</p>
                <p className="mt-2 font-semibold text-muted-foreground">{current.service_name}</p>
                <div className="mt-8 grid gap-3 sm:grid-cols-2">
                  {current.status === "calling" && (
                    <>
                      <Button size="lg" disabled={action.isPending} onClick={() => action.mutate({ ticket: current, kind: "start" })}>
                        <Play className="size-5" />Bắt đầu phục vụ
                      </Button>
                      <Button variant="secondary" size="lg" disabled={action.isPending} onClick={() => action.mutate({ ticket: current, kind: "recall" })}>
                        <RotateCcw className="size-5" />Gọi lại
                      </Button>
                      <Button variant="outline" disabled={action.isPending} onClick={() => action.mutate({ ticket: current, kind: "skip" })}>
                        <SkipForward className="size-4" />Bỏ qua
                      </Button>
                    </>
                  )}
                  {current.status === "serving" && (
                    <Button size="lg" disabled={action.isPending} onClick={() => action.mutate({ ticket: current, kind: "complete" })}>
                      <CheckCircle2 className="size-5" />Hoàn thành
                    </Button>
                  )}
                  <Button variant="outline" disabled={action.isPending} onClick={() => {
                    setTransferService(current.service_id);
                    setTransferTicket(current);
                  }}>
                    <Forward className="size-4" />Chuyển vé
                  </Button>
                </div>
              </div>
            ) : (
              <div className="py-8 text-center">
                <Megaphone className="mx-auto size-12 text-muted-foreground" />
                <h3 className="mt-4 text-xl font-bold">
                  {session.data.counter.status === "paused" ? "Quầy đang tạm dừng" : "Sẵn sàng gọi lượt tiếp theo"}
                </h3>
                <p className="mt-1 text-sm text-muted-foreground">
                  {session.data.counter.status === "paused"
                    ? "Tiếp tục nhận khách trước khi gọi số mới."
                    : "Hệ thống sẽ chọn vé hợp lệ theo chính sách hàng chờ."}
                </p>
                <Button
                  className="mt-6"
                  size="lg"
                  disabled={!queue.data?.some((ticket) => ticket.status === "waiting") || session.data.counter.status === "paused"}
                  loading={next.isPending}
                  onClick={() => next.mutate()}
                >
                  <BellRing className="size-5" />Gọi số tiếp theo
                </Button>
              </div>
            )}
          </CardContent>
        </Card>

        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-1">
          <Card className="p-5"><Users className="size-6 text-primary" /><p className="mt-3 text-3xl font-extrabold">{queue.data?.filter((ticket) => ticket.status === "waiting").length ?? 0}</p><p className="text-sm text-muted-foreground">Khách đang chờ</p></Card>
          <Card className="p-5"><Clock3 className="size-6 text-cyan-500" /><p className="mt-3 text-3xl font-extrabold">{queue.data?.[0]?.estimated_wait_minutes != null ? `${Math.round(queue.data[0].estimated_wait_minutes)}′` : "—"}</p><p className="text-sm text-muted-foreground">Chờ ước tính</p></Card>
          <Card className="p-5"><CheckCircle2 className="size-6 text-emerald-500" /><p className="mt-3 text-3xl font-extrabold">{performance.data?.completed_count ?? 0}</p><p className="text-sm text-muted-foreground">Đã hoàn thành trong ca</p></Card>
          <Card className="p-5"><SkipForward className="size-6 text-amber-500" /><p className="mt-3 text-3xl font-extrabold">{performance.data?.skipped_count ?? 0}</p><p className="text-sm text-muted-foreground">Lượt đã bỏ qua</p></Card>
        </div>
      </div>

      <Card className="mt-5">
        <CardHeader><CardTitle>Hàng chờ hiện tại</CardTitle></CardHeader>
        <CardContent>
          {queue.isLoading ? (
            <div className="space-y-2">{[1, 2, 3].map((item) => <Skeleton key={item} className="h-14" />)}</div>
          ) : queue.isError ? (
            <ErrorState error={queue.error} retry={() => void queue.refetch()} />
          ) : !queue.data?.length ? (
            <EmptyState title="Hàng chờ đang trống" description="Khách mới sẽ xuất hiện tự động tại đây." />
          ) : (
            <div className="divide-y">
              {queue.data.map((ticket) => (
                <div key={ticket.id} className="flex flex-wrap items-center gap-3 py-3">
                  <span className="text-xl font-extrabold">{ticket.display_number}</span>
                  <span className="min-w-0 flex-1 truncate text-sm text-muted-foreground">{ticket.service_name}</span>
                  <Badge>{ticket.status === "skipped" ? "Đã bỏ qua" : `${ticket.people_ahead} trước`}</Badge>
                  {ticket.status === "skipped" && (
                    <Button size="sm" variant="outline" disabled={action.isPending} onClick={() => action.mutate({ ticket, kind: "requeue" })}>
                      <Undo2 className="size-4" />Đưa lại hàng chờ
                    </Button>
                  )}
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>

      <Dialog open={endOpen} onOpenChange={setEndOpen}>
        <DialogContent>
          <DialogTitle>Kết thúc ca làm việc?</DialogTitle>
          <DialogDescription>Bạn cần hoàn tất hoặc chuyển vé đang phục vụ trước khi đóng quầy. Backend sẽ kiểm tra trạng thái hợp lệ.</DialogDescription>
          {end.isError && <p className="mt-4 text-sm text-red-600">{end.error.message}</p>}
          <div className="mt-6 flex justify-end gap-2">
            <Button variant="outline" onClick={() => setEndOpen(false)}>Tiếp tục làm việc</Button>
            <Button variant="destructive" loading={end.isPending} onClick={() => end.mutate()}>Kết thúc ca</Button>
          </div>
        </DialogContent>
      </Dialog>

      <Dialog open={!!transferTicket} onOpenChange={(open) => !open && setTransferTicket(undefined)}>
        <DialogContent>
          <DialogTitle>Chuyển vé {transferTicket?.display_number}</DialogTitle>
          <DialogDescription>Chọn dịch vụ đích, sau đó chuyển vào hàng chờ chung hoặc chuyển đến một quầy đang mở.</DialogDescription>
          <label className="mt-4 block text-sm font-semibold">
            Dịch vụ đích
            <Select className="mt-2" value={transferService} onChange={(event) => setTransferService(event.target.value)}>
              <option value="">Chọn dịch vụ</option>
              {transferServices.data?.map((service) => <option key={service.id} value={service.id}>{service.name}</option>)}
            </Select>
          </label>
          {transferServices.isError && <p role="alert" className="mt-2 text-sm text-red-600">{transferServices.error.message}</p>}
          <div className="mt-5 grid gap-2">
            <Button
              variant="outline"
              loading={transfer.isPending}
              disabled={!transferServices.data?.some((service) => service.id === transferService)}
              onClick={() => transfer.mutate(undefined)}
            >
              Chuyển vào hàng chờ dịch vụ
            </Button>
            {transferTargets.map((counter) => (
              <Button key={counter.id} variant="outline" loading={transfer.isPending} onClick={() => transfer.mutate(counter.id)}>{counter.name}</Button>
            ))}
            {!transferTargets.length && <p className="text-sm text-muted-foreground">Không có quầy đích phù hợp đang mở.</p>}
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
}
