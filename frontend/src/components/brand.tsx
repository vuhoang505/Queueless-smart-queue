import { Link } from "react-router-dom";
import { Layers3 } from "lucide-react";
import { cn } from "@/lib/utils";

export function Brand({ compact = false, className }: { compact?: boolean; className?: string }) {
  return <Link to="/" className={cn("inline-flex items-center gap-2 font-extrabold tracking-tight", className)} aria-label="QueueLess - trang chủ"><span className="grid size-9 place-items-center rounded-xl bg-gradient-to-br from-indigo-600 via-violet-600 to-cyan-500 text-white shadow-lg shadow-indigo-500/20"><Layers3 className="size-5" /></span>{!compact && <span className="text-xl">Queue<span className="text-gradient">Less</span></span>}</Link>;
}
