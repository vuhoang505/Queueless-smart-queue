import { AnimatePresence, motion } from "framer-motion";
import { CheckCircle2, Info, X, XCircle } from "lucide-react";
import { useToast } from "@/stores/toast";

export function Toaster() {
  const { messages, dismiss } = useToast();
  return <div className="pointer-events-none fixed inset-x-4 top-4 z-[100] ml-auto flex max-w-sm flex-col gap-2" aria-live="polite"><AnimatePresence>{messages.map((message) => {
    const Icon = message.type === "error" ? XCircle : message.type === "success" ? CheckCircle2 : Info;
    return <motion.div key={message.id} initial={{ opacity: 0, x: 30 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: 30 }} className="pointer-events-auto glass flex items-start gap-3 rounded-2xl p-4 shadow-xl"><Icon className={`mt-0.5 size-5 shrink-0 ${message.type === "error" ? "text-red-500" : message.type === "success" ? "text-emerald-500" : "text-cyan-500"}`} /><div className="min-w-0 flex-1"><p className="font-semibold">{message.title}</p>{message.description && <p className="mt-0.5 text-sm text-muted-foreground">{message.description}</p>}</div><button aria-label="Đóng thông báo" className="rounded p-1 hover:bg-muted" onClick={() => dismiss(message.id)}><X className="size-4" /></button></motion.div>;
  })}</AnimatePresence></div>;
}
