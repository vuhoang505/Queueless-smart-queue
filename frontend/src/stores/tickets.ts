import { create } from "zustand";
import { persist } from "zustand/middleware";

interface SavedTicket { ticketId: string; accessToken: string; displayNumber: string; branchName: string; savedAt: string }
interface TicketState {
  tickets: SavedTicket[];
  save: (ticket: SavedTicket) => void;
  remove: (ticketId: string) => void;
  tokenFor: (ticketId: string) => string | undefined;
}

export const useTicketStore = create<TicketState>()(
  persist(
    (set, get) => ({
      tickets: [],
      save: (ticket) => set(({ tickets }) => ({ tickets: [ticket, ...tickets.filter((item) => item.ticketId !== ticket.ticketId)].slice(0, 10) })),
      remove: (ticketId) => set(({ tickets }) => ({ tickets: tickets.filter((item) => item.ticketId !== ticketId) })),
      tokenFor: (ticketId) => get().tickets.find((item) => item.ticketId === ticketId)?.accessToken,
    }),
    { name: "queueless-tickets" },
  ),
);
