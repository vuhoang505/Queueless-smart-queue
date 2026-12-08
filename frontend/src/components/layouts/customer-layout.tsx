import { Outlet, Link } from "react-router-dom";
import { TicketCheck } from "lucide-react";
import { Brand } from "@/components/brand";
import { ThemeToggle } from "@/components/theme-toggle";
import { OfflineBanner } from "@/components/ui/feedback";
import { useNetworkStatus } from "@/hooks/use-network";

export function CustomerLayout() {
  const online = useNetworkStatus();
  return <div className="min-h-screen">{!online && <OfflineBanner />}<header className="sticky top-0 z-40 border-b bg-background/80 backdrop-blur-xl"><div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-4"><Brand /><nav className="flex items-center gap-1"><Link to="/ve-cua-toi" className="inline-flex min-h-10 items-center gap-2 rounded-xl px-3 text-sm font-semibold hover:bg-muted"><TicketCheck className="size-4" /><span className="hidden sm:inline">Vé của tôi</span></Link><ThemeToggle /></nav></div></header><main className="mx-auto max-w-6xl px-4 py-6 sm:py-10"><Outlet /></main><footer className="mt-12 border-t py-7 text-center text-sm text-muted-foreground">QueueLess · Hàng chờ thông minh, thời gian thuộc về bạn.</footer></div>;
}
