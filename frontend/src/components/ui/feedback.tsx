import { AlertCircle, Inbox, LoaderCircle, WifiOff } from "lucide-react";
import { Button } from "./button";

export function Skeleton({ className = "h-5 w-full" }: { className?: string }) { return <div aria-hidden className={`animate-pulse rounded-xl bg-muted ${className}`} />; }
export function PageLoader({ label = "Đang tải dữ liệu" }: { label?: string }) { return <div className="flex min-h-64 items-center justify-center gap-3 text-sm text-muted-foreground"><LoaderCircle className="size-5 animate-spin" /><span>{label}</span></div>; }
export function EmptyState({ title = "Chưa có dữ liệu", description = "Dữ liệu sẽ xuất hiện tại đây khi có phát sinh.", action }: { title?: string; description?: string; action?: React.ReactNode }) {
  return <div className="flex min-h-48 flex-col items-center justify-center rounded-2xl border border-dashed p-6 text-center"><Inbox className="mb-3 size-9 text-muted-foreground" /><h3 className="font-semibold">{title}</h3><p className="mt-1 max-w-sm text-sm text-muted-foreground">{description}</p>{action && <div className="mt-4">{action}</div>}</div>;
}
export function ErrorState({ error, retry }: { error: unknown; retry?: () => void }) {
  const message = error instanceof Error ? error.message : "Không thể tải dữ liệu. Vui lòng thử lại.";
  return <div role="alert" className="flex min-h-48 flex-col items-center justify-center rounded-2xl border border-red-500/30 bg-red-500/5 p-6 text-center"><AlertCircle className="mb-3 size-9 text-red-500" /><h3 className="font-semibold">Đã xảy ra lỗi</h3><p className="mt-1 max-w-md text-sm text-muted-foreground">{message}</p>{retry && <Button className="mt-4" variant="outline" onClick={retry}>Thử lại</Button>}</div>;
}
export function OfflineBanner() { return <div role="status" className="flex items-center justify-center gap-2 bg-amber-500 px-3 py-2 text-center text-sm font-semibold text-zinc-950"><WifiOff className="size-4" />Bạn đang ngoại tuyến. Mã vé vẫn được lưu trên thiết bị nhưng trạng thái chưa thể đồng bộ.</div>; }
