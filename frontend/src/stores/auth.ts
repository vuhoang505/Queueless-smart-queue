import { create } from "zustand";
import { persist } from "zustand/middleware";
import type { AuthTokens, CurrentUser } from "@/types/api";

interface AuthState {
  accessToken: string | null;
  refreshToken: string | null;
  user: CurrentUser | null;
  setSession: (session: AuthTokens) => void;
  clearSession: () => void;
}

export const useAuthStore = create<AuthState>()(
  persist(
    (set) => ({
      accessToken: null,
      refreshToken: null,
      user: null,
      setSession: ({ access_token, refresh_token, user }) => set({ accessToken: access_token, refreshToken: refresh_token, user }),
      clearSession: () => set({ accessToken: null, refreshToken: null, user: null }),
    }),
    { name: "queueless-auth", partialize: ({ refreshToken, user }) => ({ refreshToken, user }) },
  ),
);
