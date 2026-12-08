import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function formatDateTime(value?: string | null, timeZone?: string) {
  if (!value) return "—";
  return new Intl.DateTimeFormat("vi-VN", {
    dateStyle: "short",
    timeStyle: "short",
    timeZone,
  }).format(new Date(value));
}

export function formatMinutes(value?: number | null) {
  if (value == null) return "Đang tính";
  if (value < 1) return "Dưới 1 phút";
  return `Khoảng ${Math.round(value)} phút`;
}

export function newIdempotencyKey() {
  return crypto.randomUUID();
}
