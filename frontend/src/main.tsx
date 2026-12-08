import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { App } from "./app";
import { Toaster } from "@/components/ui/toaster";
import { useAuthStore } from "@/stores/auth";
import "@/styles/globals.css";

function SessionApp() {
  const [queryClient] = React.useState(() => new QueryClient({
    defaultOptions: {
      queries: {
        staleTime: 15_000,
        retry: (count, error) => !(error instanceof Error && "status" in error && Number(error.status) < 500) && count < 2,
        refetchOnWindowFocus: false,
      },
      mutations: { retry: false },
    },
  }));
  return <QueryClientProvider client={queryClient}><App /><Toaster /></QueryClientProvider>;
}

function Root() {
  const userId = useAuthStore((state) => state.user?.id);
  return <BrowserRouter><SessionApp key={userId ?? "public"} /></BrowserRouter>;
}

ReactDOM.createRoot(document.getElementById("root")!).render(<React.StrictMode><Root /></React.StrictMode>);
