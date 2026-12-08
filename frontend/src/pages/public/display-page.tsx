import { useCallback, useEffect, useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import { BellRing, Maximize, Radio, Volume2, VolumeX } from "lucide-react";
import { useParams } from "react-router-dom";
import { publicApi } from "@/services/endpoints";
import { useRealtime } from "@/hooks/use-realtime";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { ErrorState, PageLoader } from "@/components/ui/feedback";
import { formatDateTime } from "@/lib/utils";

function announce(displayNumber: string, counterName?: string | null) {
  if (!("speechSynthesis" in window)) return;
  window.speechSynthesis.cancel();
  const spokenNumber = displayNumber.split("").join(" ");
  const utterance = new SpeechSynthesisUtterance(`Mời số ${spokenNumber}, đến ${counterName || "quầy phục vụ"}`);
  utterance.lang = "vi-VN"; utterance.rate = .86; utterance.pitch = 1;
  window.speechSynthesis.speak(utterance);
}

export function DisplayPage() {
  const { branchId = "" } = useParams(); const client = useQueryClient(); const reduced = useReducedMotion();
  const [sound, setSound] = useState(false); const initialized = useRef(false); const lastCall = useRef<string | undefined>(undefined);
  const branch = useQuery({ queryKey: ["public-branch", branchId], queryFn: () => publicApi.branch(branchId), enabled: !!branchId });
  const snapshot = useQuery({ queryKey: ["queue-snapshot", branchId], queryFn: () => publicApi.queueSnapshot(branchId), enabled: !!branchId, refetchInterval: 60_000 });
  const getTicket = useCallback(async () => (await publicApi.websocketTicket(branchId)).ticket, [branchId]);
  const connection = useRealtime({ channel: `public:branch:${branchId}`, getTicket, sinceVersion: snapshot.data?.version ?? 0, enabled: !!branchId, onEvent: (event) => {
    if (event.type === "ticket.recalled" && !event.replayed && sound) {
      const recalled = [...(snapshot.data?.now_serving ?? []), ...(snapshot.data?.recent_calls ?? [])]
        .find((ticket) => ticket.id === event.payload?.ticket_id);
      if (recalled) announce(recalled.display_number, recalled.counter_name);
    }
    void client.invalidateQueries({ queryKey: ["queue-snapshot", branchId] });
  } });
  const newest = snapshot.data?.recent_calls[0] ?? snapshot.data?.now_serving[0];
  useEffect(() => {
    if (!newest) return;
    if (!initialized.current) { initialized.current = true; lastCall.current = newest.id; return; }
    if (lastCall.current !== newest.id) { lastCall.current = newest.id; if (sound) announce(newest.display_number, newest.counter_name); }
  }, [newest, sound]);
  if (branch.isLoading || snapshot.isLoading) return <div className="grid min-h-screen place-items-center"><PageLoader /></div>;
  if (branch.isError || snapshot.isError) return <div className="p-8"><ErrorState error={branch.error ?? snapshot.error} /></div>;
  const serving = snapshot.data?.now_serving ?? [];
  return <main className="min-h-screen overflow-hidden bg-zinc-950 p-5 text-white sm:p-8"><div className="fixed inset-0 bg-[radial-gradient(circle_at_15%_10%,rgba(99,102,241,.30),transparent_35%),radial-gradient(circle_at_90%_80%,rgba(6,182,212,.20),transparent_35%)]" /><div className="relative mx-auto flex min-h-[calc(100vh-4rem)] max-w-[1800px] flex-col"><header className="flex flex-wrap items-center justify-between gap-4"><div><p className="text-sm font-bold tracking-[.25em] text-cyan-300">QUEUELESS</p><h1 className="mt-1 text-2xl font-extrabold sm:text-4xl">{branch.data?.name}</h1></div><div className="flex items-center gap-2"><Badge className="border-emerald-400/30 bg-emerald-400/10 text-emerald-300"><Radio className={`mr-1 size-3 ${connection === "connected" ? "animate-pulse" : ""}`} />{connection === "connected" ? "Trực tuyến" : "Đang kết nối lại"}</Badge><Button variant="outline" className="border-white/20 bg-white/5 text-white hover:bg-white/10" onClick={() => { setSound((value) => !value); if (!sound) { const sample = new SpeechSynthesisUtterance(""); sample.lang = "vi-VN"; speechSynthesis.speak(sample); } }}>{sound ? <Volume2 className="size-5" /> : <VolumeX className="size-5" />}<span className="hidden sm:inline">{sound ? "Đã bật âm thanh" : "Bật âm thanh"}</span></Button><Button size="icon" variant="outline" className="border-white/20 bg-white/5 text-white" aria-label="Toàn màn hình" onClick={() => void document.documentElement.requestFullscreen()}><Maximize /></Button></div></header>
      <section className="mt-8 grid flex-1 gap-6 lg:grid-cols-[1fr_360px]"><div className="grid content-center gap-5 sm:grid-cols-2">{serving.length ? serving.slice(0, 4).map((ticket, index) => <AnimatePresence key={ticket.id}><motion.article initial={reduced ? false : { opacity: 0, scale: .9 }} animate={{ opacity: 1, scale: 1 }} className={`relative overflow-hidden rounded-[2rem] border p-7 text-center backdrop-blur-xl ${index === 0 ? "border-cyan-300/50 bg-gradient-to-br from-indigo-500/35 to-cyan-400/20 shadow-[0_0_80px_-20px_rgba(34,211,238,.6)]" : "border-white/15 bg-white/[.07]"}`}><div className="absolute inset-x-0 top-0 h-2 bg-gradient-to-r from-violet-500 to-cyan-300" /><p className="text-sm font-bold uppercase tracking-[.25em] text-zinc-300">Đang mời</p><p className="my-4 text-[clamp(4.5rem,12vw,10rem)] font-black leading-none tracking-tighter">{ticket.display_number}</p><p className="inline-flex items-center gap-2 rounded-2xl bg-white px-5 py-3 text-2xl font-extrabold text-zinc-950"><BellRing className="size-6" />{ticket.counter_name || "Quầy phục vụ"}</p></motion.article></AnimatePresence>) : <div className="col-span-full grid min-h-96 place-items-center rounded-[2rem] border border-white/10 bg-white/5 text-center"><div><BellRing className="mx-auto size-16 text-zinc-500" /><p className="mt-5 text-3xl font-bold">Đang chờ lượt gọi tiếp theo</p></div></div>}</div>
        <aside className="rounded-[2rem] border border-white/10 bg-white/[.06] p-6 backdrop-blur-xl"><div className="flex items-center justify-between"><h2 className="text-xl font-bold">Vừa gọi</h2><span className="text-sm text-zinc-400">{snapshot.data?.waiting_count ?? 0} đang chờ</span></div><div className="mt-5 divide-y divide-white/10">{snapshot.data?.recent_calls.slice(0, 8).map((ticket) => <div key={ticket.id} className="flex items-center gap-3 py-4"><span className="flex-1 text-3xl font-black tracking-tight">{ticket.display_number}</span><div className="text-right"><p className="font-bold text-cyan-300">{ticket.counter_name}</p><p className="text-xs text-zinc-500">{formatDateTime(ticket.called_at)}</p></div></div>)}{!snapshot.data?.recent_calls.length && <p className="py-10 text-center text-zinc-500">Chưa có lượt gọi</p>}</div></aside></section><footer className="mt-6 flex items-center justify-between text-sm text-zinc-500"><span>Vui lòng theo dõi màn hình và thông báo trên vé</span><span>Cập nhật {formatDateTime(snapshot.data?.generated_at)}</span></footer></div></main>;
}
