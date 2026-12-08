import { useDeferredValue, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { motion, useReducedMotion } from "framer-motion";
import { ArrowRight, Clock3, MapPin, Search, ShieldCheck, Sparkles, TimerReset } from "lucide-react";
import { Link } from "react-router-dom";
import { publicApi } from "@/services/endpoints";
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { EmptyState, ErrorState, Skeleton } from "@/components/ui/feedback";
import { PageTransition } from "@/components/page-transition";

export function HomePage() {
  const [search, setSearch] = useState("");
  const deferredSearch = useDeferredValue(search.trim());
  const reduced = useReducedMotion();
  const branches = useQuery({ queryKey: ["public-branches", deferredSearch], queryFn: () => publicApi.branches(deferredSearch), staleTime: 30_000 });
  return <PageTransition><section className="relative overflow-hidden rounded-[2rem] border bg-card/70 px-5 py-12 shadow-glow backdrop-blur sm:px-10 sm:py-16"><div className="absolute -right-20 -top-24 size-72 rounded-full bg-cyan-400/15 blur-3xl" /><div className="absolute -bottom-24 left-1/4 size-72 rounded-full bg-violet-500/15 blur-3xl" /><div className="relative max-w-3xl"><Badge className="border-indigo-400/30 bg-indigo-500/10 text-indigo-600 dark:text-indigo-300"><Sparkles className="mr-1.5 size-3.5" />Không cần xếp hàng tại chỗ</Badge><motion.h1 initial={reduced ? false : { opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} className="mt-5 text-4xl font-extrabold leading-tight tracking-tight sm:text-6xl">Lấy số trước.<br /><span className="text-gradient">Dành thời gian cho bạn.</span></motion.h1><p className="mt-5 max-w-2xl text-base leading-relaxed text-muted-foreground sm:text-lg">Chọn chi nhánh, nhận số trực tuyến và theo dõi lượt phục vụ theo thời gian thực — không cần tài khoản.</p><div className="relative mt-8 max-w-xl"><Search className="absolute left-4 top-1/2 size-5 -translate-y-1/2 text-muted-foreground" /><Input value={search} onChange={(event) => setSearch(event.target.value)} className="min-h-14 rounded-2xl bg-background pl-12 pr-4 text-base shadow-lg" placeholder="Tìm chi nhánh hoặc địa chỉ…" aria-label="Tìm chi nhánh" /></div></div></section>
    <section className="py-12"><div className="mb-5 flex items-end justify-between gap-3"><div><p className="text-sm font-semibold text-primary">ĐIỂM PHỤC VỤ</p><h2 className="mt-1 text-2xl font-bold">Chi nhánh gần bạn</h2></div>{branches.data && <span className="text-sm text-muted-foreground">{branches.data.total} chi nhánh</span>}</div>{branches.isLoading ? <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">{[1,2,3].map((item) => <Skeleton key={item} className="h-52" />)}</div> : branches.isError ? <ErrorState error={branches.error} retry={() => void branches.refetch()} /> : !branches.data?.items.length ? <EmptyState title="Không tìm thấy chi nhánh" description="Thử tên hoặc địa chỉ khác." /> : <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">{branches.data.items.map((branch) => <Card key={branch.id} className="group flex flex-col overflow-hidden transition hover:-translate-y-1 hover:shadow-xl"><div className="h-1.5 bg-gradient-to-r from-indigo-500 via-violet-500 to-cyan-400" /><div className="flex flex-1 flex-col p-5"><div className="flex items-start justify-between gap-3"><h3 className="text-lg font-bold">{branch.name}</h3><Badge className={branch.is_open ? "border-emerald-500/20 bg-emerald-500/10 text-emerald-600" : "border-zinc-500/20 bg-zinc-500/10 text-zinc-500"}>{branch.is_open ? "Đang mở" : "Đã đóng"}</Badge></div><p className="mt-3 flex gap-2 text-sm text-muted-foreground"><MapPin className="mt-0.5 size-4 shrink-0" />{branch.address}</p><p className="mt-2 flex items-center gap-2 text-sm text-muted-foreground"><Clock3 className="size-4" />{branch.today_hours || "Liên hệ chi nhánh"}</p><Button asChild disabled={!branch.is_open} className="mt-5 w-full"><Link to={`/chi-nhanh/${branch.id}`}>{branch.is_open ? "Chọn dịch vụ" : "Xem thông tin"}<ArrowRight className="size-4 transition-transform group-hover:translate-x-1" /></Link></Button></div></Card>)}</div>}</section>
    <section className="grid gap-4 pb-8 sm:grid-cols-3">{[
      { Icon: TimerReset, title: "Theo dõi realtime", description: "Biết chính xác còn bao nhiêu lượt phía trước." },
      { Icon: ShieldCheck, title: "Riêng tư & an toàn", description: "Mỗi vé có mã truy cập riêng, không lộ thông tin cá nhân." },
      { Icon: Sparkles, title: "Không cần tài khoản", description: "Lấy số trong vài thao tác, lưu vé ngay trên thiết bị." },
    ].map(({ Icon, title, description }) => <div key={title} className="rounded-2xl border bg-card/60 p-5"><Icon className="size-7 text-primary" /><h3 className="mt-3 font-bold">{title}</h3><p className="mt-1 text-sm leading-relaxed text-muted-foreground">{description}</p></div>)}</section></PageTransition>;
}
