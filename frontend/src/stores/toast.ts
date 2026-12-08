import { create } from "zustand";

export interface ToastMessage { id: string; title: string; description?: string; type?: "success" | "error" | "info" }
interface ToastState { messages: ToastMessage[]; show: (message: Omit<ToastMessage, "id">) => void; dismiss: (id: string) => void }
export const useToast = create<ToastState>((set, get) => ({
  messages: [],
  show: (message) => {
    const id = crypto.randomUUID();
    set(({ messages }) => ({ messages: [...messages, { ...message, id }] }));
    window.setTimeout(() => get().dismiss(id), 4500);
  },
  dismiss: (id) => set(({ messages }) => ({ messages: messages.filter((item) => item.id !== id) })),
}));
export const toast = (message: Omit<ToastMessage, "id">) => useToast.getState().show(message);
