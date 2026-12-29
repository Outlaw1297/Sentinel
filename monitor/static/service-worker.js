const SHELL_CACHE = "sentinel-shell-v31";
const NETWORK_FIRST_STATIC = new Set([
  "/static/settings.js",
  "/static/app.js",
  "/static/frostguard-snapshots.js",
  "/static/frostguard-export.js",
  "/static/restore-shared.js",
  "/stats",
  "/static/frostguard-stats/dashboard.css",
  "/static/frostguard-stats/dashboard.js",
]);
const NOTIFICATION_ICON = "/static/icons/notification-icon.png?v=1";
const NOTIFICATION_BADGE = "/static/icons/notification-badge.png?v=1";
const SHELL_ASSETS = [
  "/",
  "/favicon.ico",
  "/favicon.png?v=7",
  "/static/styles.css?v=80",
  "/static/app.js?v=85",
  "/static/frostguard-snapshots.js?v=2",
  "/static/frostguard-export.js?v=1",
  "/static/settings.js?v=78",
  "/static/restore-shared.js?v=6",
  "/static/notifications.js?v=9",
  "/static/sentinel-icons.js?v=1",
  "/static/manifest.webmanifest",
  "/static/icons/sentinel-logo.png?v=5",
  "/static/icons/icon-192.png?v=7",
  "/static/icons/icon-512.png?v=7",
  "/static/icons/apple-touch-icon.png?v=7",
  "/static/icons/notification-icon.png?v=1",
  "/static/icons/notification-badge.png?v=1",
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(SHELL_CACHE).then((cache) => cache.addAll(SHELL_ASSETS)).catch(() => undefined),
  );
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((key) => key !== SHELL_CACHE).map((key) => caches.delete(key))),
    ),
  );
  self.clients.claim();
});

self.addEventListener("fetch", (event) => {
  const url = new URL(event.request.url);
  if (url.pathname.startsWith("/api/")) {
    return;
  }
  if (event.request.method !== "GET") {
    return;
  }

  if (NETWORK_FIRST_STATIC.has(url.pathname) || url.pathname === "/" || url.pathname === "/stats") {
    event.respondWith(
      fetch(event.request)
        .then((response) => {
          if (response.ok && url.origin === self.location.origin) {
            const copy = response.clone();
            caches.open(SHELL_CACHE).then((cache) => cache.put(event.request, copy));
          }
          return response;
        })
        .catch(() => caches.match(event.request)),
    );
    return;
  }

  event.respondWith(
    caches.match(event.request).then((cached) => {
      const network = fetch(event.request)
        .then((response) => {
          if (response.ok && url.origin === self.location.origin && !url.pathname.startsWith("/api/")) {
            const copy = response.clone();
            caches.open(SHELL_CACHE).then((cache) => cache.put(event.request, copy));
          }
          return response;
        })
        .catch(() => cached);
      return cached || network;
    }),
  );
});

function notificationOptions(payload = {}) {
  const options = {
    body: payload.body || "",
    tag: payload.tag || "sentinel",
    // Large color icon for expanded/popup notifications.
    icon: payload.icon || NOTIFICATION_ICON,
    // Status-bar / condensed tray icon: Android expects a white alpha mask.
    badge: payload.badge || NOTIFICATION_BADGE,
    data: {
      url: payload.url || "/",
      snapshot: payload.snapshot || "",
    },
    renotify: true,
  };
  if (payload.image) {
    options.image = new URL(payload.image, self.location.origin).href;
  }
  if (payload.snapshot) {
    options.actions = [{ action: "view-snapshot", title: "View screenshot" }];
  }
  return options;
}

self.addEventListener("push", (event) => {
  let payload = {};
  try {
    payload = event.data ? event.data.json() : {};
  } catch (_error) {
    payload = { title: "Sentinel", body: event.data ? event.data.text() : "" };
  }

  const title = payload.title || "Sentinel";
  event.waitUntil(self.registration.showNotification(title, notificationOptions(payload)));
});

self.addEventListener("message", (event) => {
  const data = event.data || {};
  if (data.type !== "local-notification") {
    return;
  }
  event.waitUntil(
    self.registration.showNotification(
      data.title || "Sentinel",
      notificationOptions({
        body: data.body || "",
        tag: data.tag || "sentinel-local",
        url: data.url || "/",
      }),
    ),
  );
});

function showSnapshotIn(client, path) {
  return new Promise((resolve) => {
    const channel = new MessageChannel();
    const finish = (shown) => {
      clearTimeout(timer);
      channel.port1.close();
      resolve(shown);
    };
    const timer = setTimeout(() => finish(false), 800);
    channel.port1.onmessage = () => finish(true);
    client.postMessage({ type: "open-snapshot", path }, [channel.port2]);
  });
}

async function openNotificationTarget(data) {
  const target = new URL(data.url || "/", self.location.origin).href;
  const clients = await self.clients.matchAll({ type: "window", includeUncontrolled: true });
  const windows = clients.filter((client) => "focus" in client);
  const client = windows.find((item) => new URL(item.url).pathname === "/") || windows[0];
  if (client) {
    const focused = await client.focus().catch(() => client);
    if (data.snapshot && new URL(focused.url).pathname === "/" && (await showSnapshotIn(focused, data.snapshot))) {
      return focused;
    }
    try {
      return await focused.navigate(target);
    } catch (_error) {
      /* Uncontrolled windows cannot be navigated; open a new one. */
    }
  }
  if (self.clients.openWindow) {
    return self.clients.openWindow(target);
  }
  return undefined;
}

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  event.waitUntil(openNotificationTarget(event.notification.data || {}));
});
