/* v3-notifications.jsx — notification bell + modal.
 *
 * Reads/writes through `notificationsStore` (shared.jsx) which wraps
 * /api/notifications*. Notification shape (see core/routes.py
 * _add_notification):
 *   {
 *     id, read, created_at,
 *     type: "new_episode" | "lang_added" | "auto_download",
 *     sub_id, title, series_url, site, cover, language,
 *     episodes: [{season, episode, title} | {movie:true, title, url}],
 *     count,
 *   }
 *
 * Globals exposed: NotificationBellButton, V3NotificationModal
 */

function _notifIcon(type) {
  switch (type) {
    case "auto_download": return "download";
    case "lang_added":    return "sparkle";
    case "test":          return "bell";
    case "new_episode":
    default:              return "film";
  }
}

function _notifText(n) {
  const count = n.count || (n.episodes ? n.episodes.length : 0) || 1;
  const epWord = count === 1 ? "episode" : "episodes";
  const title = n.title || "Untitled";
  switch (n.type) {
    case "auto_download":
      return `${count} ${epWord} of "${title}" downloaded automatically`;
    case "lang_added":
      return `${n.language || "Preferred language"} now available for ${count} ${epWord} of "${title}"`;
    case "test":
      return title;
    case "new_episode":
    default:
      return `${count} new ${epWord} of "${title}"`;
  }
}

function _notifSubtext(n) {
  if (n.type === "test") return n.body || "";
  const eps = n.episodes || [];
  if (!eps.length) return "";
  const labels = eps.slice(0, 3).map(ep => ep.movie ? (ep.title || "Film") : `S${ep.season}E${ep.episode}`);
  const extra = eps.length - labels.length;
  return labels.join(", ") + (extra > 0 ? ` +${extra} more` : "");
}

function _notifTime(iso) {
  if (!iso) return "";
  const then = new Date(iso).getTime();
  if (isNaN(then)) return "";
  const diffMin = Math.max(0, Math.floor((Date.now() - then) / 60000));
  if (diffMin < 1)  return "just now";
  if (diffMin < 60) return `${diffMin}m ago`;
  const diffHr = Math.floor(diffMin / 60);
  if (diffHr < 24) return `${diffHr}h ago`;
  return `${Math.floor(diffHr / 24)}d ago`;
}

// Convert a notification into a series-item object for onOpenSeries(),
// pre-selecting the relevant episodes in the download modal.
function _notifToItem(n) {
  const eps = n.episodes || [];
  const preselect = eps
    .filter(e => !e.movie && e.season != null && e.episode != null)
    .map(e => ({ season: e.season, episode: e.episode }));
  return {
    id: n.sub_id || n.series_url || n.title,
    title: n.title || "",
    url: n.series_url || "",
    series_url: n.series_url || "",
    site: n.site || "",
    cover: n.cover || "",
    hue: _hueFromTitle(n.title || ""),
    kind: "series",
    langs: n.language ? [n.language] : ["de-dub", "en-sub", "de-sub"],
    hosters: ["VOE", "Vidoza"],
    match: 1,
    isSubscribed: !!n.sub_id,
    subId: n.sub_id,
    preselect,
  };
}

function NotificationBellButton({ size = 15, style = {} }) {
  const [unread, setUnread] = React.useState(() => window.notificationsStore?.unreadCount() || 0);

  React.useEffect(() => {
    const handler = () => setUnread(window.notificationsStore?.unreadCount() || 0);
    handler();
    window.addEventListener("al:notifications-changed", handler);
    return () => window.removeEventListener("al:notifications-changed", handler);
  }, []);

  return (
    <button
      onClick={() => window.notificationsStore?.open()}
      title="Notifications"
      style={{
        background: "transparent", border: "none", color: v3.textDim, cursor: "pointer",
        padding: 6, position: "relative", display: "flex", alignItems: "center", ...style,
      }}
    >
      <Icon name="bell" size={size} />
      {unread > 0 && (
        <span style={{ position: "absolute", top: 2, right: 2, width: 6, height: 6, borderRadius: "50%", background: v3.active }}></span>
      )}
    </button>
  );
}

function NotificationRow({ n, onOpen, onToggleRead, onDelete }) {
  const clickable = !!(n.series_url || n.sub_id);
  return (
    <div
      onClick={clickable ? onOpen : undefined}
      style={{
        display: "flex", gap: 12, padding: "14px 20px",
        borderBottom: `1px solid ${v3.borderSoft}`,
        cursor: clickable ? "pointer" : "default",
        background: n.read ? "transparent" : "oklch(0.78 0.16 142 / 0.06)",
        alignItems: "flex-start",
      }}
    >
      <div style={{
        width: 32, height: 32, borderRadius: "50%", flexShrink: 0,
        background: v3.bgInset, border: `1px solid ${v3.borderSoft}`,
        display: "flex", alignItems: "center", justifyContent: "center",
        color: n.read ? v3.textMute : v3.active,
      }}>
        <Icon name={_notifIcon(n.type)} size={14} />
      </div>
      <div style={{ flex: 1, minWidth: 0 }}>
        <div style={{ fontFamily: "Geist, sans-serif", fontSize: 12.5, color: v3.text, lineHeight: 1.4, fontWeight: n.read ? 400 : 600 }}>
          {_notifText(n)}
        </div>
        {_notifSubtext(n) && (
          <div style={{ fontFamily: "'Geist Mono', monospace", fontSize: 10, color: v3.textMute, marginTop: 4 }}>
            {_notifSubtext(n)}
          </div>
        )}
        <div style={{ fontFamily: "'Geist Mono', monospace", fontSize: 9.5, color: v3.textMute, marginTop: 6, letterSpacing: "0.04em" }}>
          {_notifTime(n.created_at)}
        </div>
      </div>
      <div style={{ display: "flex", gap: 6, flexShrink: 0 }} onClick={e => e.stopPropagation()}>
        <button onClick={onToggleRead} title={n.read ? "Mark as unread" : "Mark as read"} style={{
          background: n.read ? v3.active : "transparent",
          border: `1px solid ${n.read ? v3.active : v3.borderSoft}`,
          color: n.read ? "#fff" : v3.textDim,
          width: 26, height: 26, borderRadius: 6, cursor: "pointer",
          display: "flex", alignItems: "center", justifyContent: "center",
        }}>
          <Icon name="check" size={12} />
        </button>
        <button onClick={onDelete} title="Delete" style={{
          background: "transparent", border: `1px solid ${v3.borderSoft}`, color: v3.textDim,
          width: 26, height: 26, borderRadius: 6, cursor: "pointer",
          display: "flex", alignItems: "center", justifyContent: "center",
        }}>
          <Icon name="trash" size={12} />
        </button>
      </div>
    </div>
  );
}

function V3NotificationModal({ mobile = false, onClose = () => {}, onOpenSeries = () => {} }) {
  const [items, setItems] = React.useState(() => window.notificationsStore?.getAll() || []);
  const [testBusy, setTestBusy] = React.useState(false);
  const [testMsg, setTestMsg]   = React.useState(null);

  // "checking" | "unsupported" | "denied" | "off" | "on"
  const [pushState, setPushState] = React.useState("checking");
  const [pushBusy, setPushBusy]   = React.useState(false);
  const [pushError, setPushError] = React.useState(null);

  React.useEffect(() => {
    const handler = () => setItems(window.notificationsStore?.getAll() || []);
    window.addEventListener("al:notifications-changed", handler);
    if (!window.notificationsStore?.loaded()) window.notificationsStore?.refresh();
    return () => window.removeEventListener("al:notifications-changed", handler);
  }, []);

  React.useEffect(() => {
    (async () => {
      if (!window.isSecureContext) { setPushState("unsupported"); setPushError("Requires HTTPS — ask your admin to enable it."); return; }
      if (!("serviceWorker" in navigator) || !("PushManager" in window)) { setPushState("unsupported"); return; }
      if (Notification.permission === "denied") { setPushState("denied"); return; }
      try {
        const reg = await navigator.serviceWorker.ready;
        const sub = await reg.pushManager.getSubscription();
        setPushState(sub ? "on" : "off");
      } catch (err) {
        setPushState("off");
      }
    })();
  }, []);

  const togglePush = async () => {
    if (pushBusy || pushState === "unsupported" || pushState === "denied" || pushState === "checking") return;
    setPushBusy(true);
    setPushError(null);
    try {
      const reg = await navigator.serviceWorker.ready;
      if (pushState === "on") {
        const sub = await reg.pushManager.getSubscription();
        if (sub) {
          await window.api.pushUnsubscribe(sub.endpoint).catch(() => {});
          await sub.unsubscribe();
        }
        setPushState("off");
      } else {
        const perm = await Notification.requestPermission();
        if (perm !== "granted") { setPushState("denied"); return; }
        const publicKey = await window.api.vapidKey();
        const sub = await reg.pushManager.subscribe({
          userVisibleOnly: true,
          applicationServerKey: _urlBase64ToUint8Array(publicKey),
        });
        await window.api.pushSubscribe(sub.toJSON());
        setPushState("on");
      }
    } catch (err) {
      console.warn("[notifications] push toggle:", err.message);
      setPushError(err.message || "Failed to enable push notifications.");
    } finally {
      setPushBusy(false);
    }
  };

  const pushCaption = pushState === "unsupported"
    ? (pushError || "Not supported in this browser.")
    : pushState === "denied"
    ? "Notifications are blocked — allow them in your browser/OS settings to enable."
    : pushError
    ? pushError
    : "Notified here even when AnyLoader isn't open, for new episodes and auto-downloads.";

  const unread = items.filter(n => !n.read).length;

  const onRowOpen = (n) => {
    if (!n.read) window.notificationsStore?.setRead(n.id, true);
    if (n.series_url || n.sub_id) {
      onOpenSeries(_notifToItem(n));
      onClose();
    }
  };

  const sendTest = async () => {
    setTestBusy(true);
    setTestMsg(null);
    try {
      const res = await window.api.sendTestNotification("Test Notification", "This is a test notification just for you.");
      const push = res?.push || { sent: 0, total: 0 };
      setTestMsg(push.total > 0
        ? `Sent — push delivered to ${push.sent}/${push.total} of your device(s)`
        : "Sent — turn on push above to also test that delivery path");
      window.notificationsStore?.refresh();
    } catch (err) {
      setTestMsg(err.message || "Failed to send test notification");
    } finally {
      setTestBusy(false);
      setTimeout(() => setTestMsg(null), 6000);
    }
  };

  const body = (
    <React.Fragment>
      <div style={{
        padding: mobile ? "0 20px 14px" : "20px 24px 16px", borderBottom: `1px solid ${v3.borderSoft}`,
        display: "flex", alignItems: "center", gap: 10, flexShrink: 0,
      }}>
        <div style={{ flex: 1 }}>
          <div style={{ fontFamily: "'Geist Mono', monospace", fontSize: 10, letterSpacing: "0.14em", textTransform: "uppercase", color: v3.textMute, marginBottom: 4 }}>
            Activity
          </div>
          <div style={{ display: "flex", alignItems: "baseline", gap: 10 }}>
            <h2 style={{ fontFamily: "Geist, sans-serif", fontSize: mobile ? 18 : 20, fontWeight: 600, letterSpacing: "-0.025em", margin: 0 }}>
              Notifications
            </h2>
            {unread > 0 && (
              <span style={{ fontFamily: "'Geist Mono', monospace", fontSize: 10.5, color: v3.active }}>
                {unread} unread
              </span>
            )}
          </div>
        </div>
        <button
          onClick={sendTest}
          disabled={testBusy}
          title="Send yourself a test notification (in-app + push)"
          style={{
            background: "transparent", border: `1px solid ${v3.borderSoft}`,
            color: v3.textDim, width: 32, height: 32, borderRadius: 6, flexShrink: 0,
            cursor: testBusy ? "default" : "pointer", opacity: testBusy ? 0.5 : 1,
            display: "flex", alignItems: "center", justifyContent: "center",
          }}
        >
          <Icon name="bell" size={13} />
        </button>
        <button
          onClick={() => window.notificationsStore?.markAllRead()}
          disabled={unread === 0}
          style={{
            background: "transparent", border: `1px solid ${v3.borderSoft}`,
            color: unread === 0 ? v3.textMute : v3.textDim,
            padding: "6px 12px", borderRadius: 6, fontFamily: "Geist, sans-serif", fontSize: 11.5,
            cursor: unread === 0 ? "default" : "pointer", opacity: unread === 0 ? 0.5 : 1,
            display: "flex", alignItems: "center", gap: 5, whiteSpace: "nowrap",
          }}
        >
          <Icon name="check" size={11} /> Check all
        </button>
        {!mobile && (
          <button onClick={onClose} style={{ background: "transparent", border: "none", color: v3.textDim, cursor: "pointer", padding: 6 }}>
            <Icon name="close" size={18} />
          </button>
        )}
      </div>

      <div style={{
        padding: mobile ? "12px 20px" : "14px 24px", borderBottom: `1px solid ${v3.borderSoft}`,
        display: "flex", alignItems: "center", gap: 10, flexShrink: 0,
      }}>
        <div style={{ flex: 1, minWidth: 0 }}>
          <div style={{ fontFamily: "Geist, sans-serif", fontSize: 13, fontWeight: 500, color: v3.text }}>
            Push notifications
          </div>
          <div style={{ fontFamily: "Geist, sans-serif", fontSize: 11.5, color: v3.textDim, marginTop: 2, lineHeight: 1.4 }}>
            {pushCaption}
          </div>
        </div>
        <Toggle on={pushState === "on"} onClick={togglePush} />
      </div>

      {testMsg && (
        <div style={{
          padding: mobile ? "10px 20px" : "10px 24px", borderBottom: `1px solid ${v3.borderSoft}`,
          fontFamily: "Geist, sans-serif", fontSize: 11.5, color: v3.textMute, flexShrink: 0,
        }}>
          {testMsg}
        </div>
      )}

      <div style={{ flex: 1, overflow: "auto" }}>
        {items.length === 0 && (
          <div style={{ padding: "60px 20px", textAlign: "center", fontFamily: "Geist, sans-serif", fontSize: 13, color: v3.textMute }}>
            No notifications yet.
          </div>
        )}
        {items.map(n => (
          <NotificationRow
            key={n.id}
            n={n}
            onOpen={() => onRowOpen(n)}
            onToggleRead={() => window.notificationsStore?.setRead(n.id, !n.read)}
            onDelete={() => window.notificationsStore?.remove(n.id)}
          />
        ))}
      </div>
    </React.Fragment>
  );

  if (mobile) {
    return (
      <div onClick={onClose} style={{
        position: "absolute", inset: 0, background: "rgba(0,0,0,0.6)",
        display: "flex", alignItems: "flex-end", justifyContent: "center", zIndex: 100,
        backdropFilter: "blur(6px)",
      }}>
        <div onClick={e => e.stopPropagation()} style={{
          width: "100%", maxHeight: "75%", background: v3.bgRaised,
          borderTopLeftRadius: 18, borderTopRightRadius: 18,
          borderTop: `1px solid ${v3.border}`,
          display: "flex", flexDirection: "column", overflow: "hidden",
        }}>
          <div style={{ padding: "10px 0", display: "flex", justifyContent: "center", flexShrink: 0 }}>
            <div style={{ width: 36, height: 4, borderRadius: 2, background: v3.border }} />
          </div>
          {body}
        </div>
      </div>
    );
  }

  return (
    <div onClick={onClose} style={{
      position: "absolute", inset: 0, background: "rgba(0,0,0,0.6)",
      display: "flex", alignItems: "center", justifyContent: "center", zIndex: 100,
      backdropFilter: "blur(8px)",
    }}>
      <div onClick={e => e.stopPropagation()} style={{
        width: 480, maxHeight: 600, background: v3.bgRaised,
        border: `1px solid ${v3.border}`, borderRadius: 12,
        display: "flex", flexDirection: "column", overflow: "hidden",
        boxShadow: "0 30px 80px rgba(0,0,0,0.6)",
      }}>
        {body}
      </div>
    </div>
  );
}

Object.assign(window, { NotificationBellButton, V3NotificationModal, notificationsToItem: _notifToItem });
