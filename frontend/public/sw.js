self.addEventListener("push", (event) => {
  let payload = {};
  try {
    payload = event.data ? event.data.json() : {};
  } catch {
    payload = { title: "QueueLess", body: event.data ? event.data.text() : "Hàng chờ vừa cập nhật." };
  }
  const title = typeof payload.title === "string" ? payload.title : "QueueLess";
  const options = {
    body: typeof payload.body === "string" ? payload.body : "Hàng chờ vừa cập nhật.",
    tag: typeof payload.tag === "string" ? payload.tag : "queueless-ticket",
    renotify: true,
    data: { url: typeof payload.url === "string" ? payload.url : "/ve-cua-toi" },
  };
  event.waitUntil(self.registration.showNotification(title, options));
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const target = new URL(event.notification.data?.url || "/ve-cua-toi", self.location.origin).href;
  event.waitUntil(
    self.clients.matchAll({ type: "window", includeUncontrolled: true }).then((clients) => {
      for (const client of clients) {
        if (client.url === target && "focus" in client) return client.focus();
      }
      return self.clients.openWindow ? self.clients.openWindow(target) : undefined;
    }),
  );
});
