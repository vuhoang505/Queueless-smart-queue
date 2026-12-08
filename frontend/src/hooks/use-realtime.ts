import { useEffect, useRef, useState } from "react";
import type { QueueEvent } from "@/types/api";

const baseWsUrl = import.meta.env.VITE_WS_URL?.trim() || `${location.protocol === "https:" ? "wss:" : "ws:"}//${location.host}/ws`;

export function useRealtime({ channel, getTicket, sinceVersion = 0, onEvent, enabled = true }: {
  channel: string;
  getTicket: () => Promise<string>;
  sinceVersion?: number;
  onEvent: (event: QueueEvent) => void;
  enabled?: boolean;
}) {
  const [state, setState] = useState<"idle" | "connecting" | "connected" | "reconnecting">("idle");
  const latest = useRef({ sinceVersion, onEvent });
  latest.current = { sinceVersion, onEvent };
  const cursor = useRef({ channel, version: sinceVersion });
  useEffect(() => {
    if (!enabled) {
      setState("idle");
      return;
    }
    if (cursor.current.channel !== channel) {
      cursor.current = { channel, version: latest.current.sinceVersion };
    }
    let disposed = false;
    let connecting = false;
    let attempt = 0;
    let socket: WebSocket | undefined;
    let timer: number | undefined;

    function scheduleReconnect() {
      if (disposed) return;
      setState("reconnecting");
      const delay = Math.min(30_000, 1_000 * 2 ** Math.min(attempt++, 5));
      timer = window.setTimeout(() => void connect(), delay + Math.random() * 500);
    }

    async function connect() {
      if (disposed || connecting || socket || !navigator.onLine) return;
      window.clearTimeout(timer);
      connecting = true;
      setState(attempt ? "reconnecting" : "connecting");
      try {
        const ticket = await getTicket();
        if (disposed || !navigator.onLine) return;
        const since = cursor.current.version || latest.current.sinceVersion;
        const url = new URL(`${baseWsUrl.replace(/\/$/, "")}/${channel}`);
        url.searchParams.set("since", String(since));
        const ws = new WebSocket(url);
        socket = ws;
        let snapshotVersion = 0;
        ws.onopen = () => ws.send(JSON.stringify({ type: "authenticate", ticket }));
        ws.onmessage = ({ data }) => {
          if (disposed) return;
          let event: QueueEvent;
          try {
            event = JSON.parse(data) as QueueEvent;
          } catch {
            return;
          }
          if (!event || typeof event.type !== "string") return;
          if (event.type === "ping") {
            ws.send(JSON.stringify({ type: "pong" }));
            return;
          }
          if (event.type === "error") return;
          if (event.type === "authenticated") {
            attempt = 0;
            setState("connected");
            if (event.snapshot) {
              snapshotVersion = event.snapshot.version;
              if (!since) cursor.current.version = snapshotVersion;
            }
          } else if (event.type === "resync_required" && event.snapshot) {
            cursor.current.version = event.snapshot.version;
          } else if (typeof event.version === "number") {
            if (event.version <= cursor.current.version) return;
            cursor.current.version = event.version;
            event.replayed = event.version <= snapshotVersion;
          }
          latest.current.onEvent(event);
        };
        ws.onclose = () => {
          socket = undefined;
          scheduleReconnect();
        };
        ws.onerror = () => ws.close();
      } catch {
        scheduleReconnect();
      } finally {
        connecting = false;
      }
    }

    const reconnect = () => void connect();
    reconnect();
    window.addEventListener("online", reconnect);
    return () => {
      disposed = true;
      window.removeEventListener("online", reconnect);
      window.clearTimeout(timer);
      if (socket) {
        socket.onclose = null;
        socket.close();
      }
    };
  }, [channel, enabled, getTicket]);
  return state;
}
