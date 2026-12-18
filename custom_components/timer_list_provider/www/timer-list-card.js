/* Timer List Card - shows the timers of a timer_list entity with live countdowns.
 * Data comes from core's `timer_list/item/subscribe` websocket command. */

const fmt = (totalSeconds) => {
  const s = Math.max(0, Math.ceil(totalSeconds));
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const pad = (n) => String(n).padStart(2, "0");
  return h > 0 ? `${h}:${pad(m)}:${pad(s % 60)}` : `${pad(m)}:${pad(s % 60)}`;
};

const esc = (s) =>
  String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

class TimerListCard extends HTMLElement {
  constructor() {
    super();
    this._timers = new Map();
    this._unsub = null;
    this._subscribedEntity = null;
    this._wasAvailable = false;
  }

  setConfig(config) {
    if (!config.entity) throw new Error("'entity' is required");
    this._config = { show_finished: false, show_paused: true, show_controls: true, ...config };
    if (!this._root) {
      this._root = this.attachShadow({ mode: "open" });
      this._root.innerHTML = `
        <style>
          .empty { color: var(--secondary-text-color); padding: 8px 0; }
          .timer { display: flex; align-items: center; gap: 8px; padding: 6px 0; }
          .info { flex: 1; min-width: 0; }
          .name { font-weight: 500; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
          .sub { font-size: 0.85em; color: var(--secondary-text-color); }
          .time { font-variant-numeric: tabular-nums; font-size: 1.3em; }
          .paused .time { color: var(--secondary-text-color); }
          .finished .time { color: var(--error-color); }
          button { background: none; border: none; cursor: pointer; padding: 4px; color: var(--primary-text-color); }
          ha-icon { --mdc-icon-size: 22px; }
        </style>
        <ha-card><div class="card-content"></div></ha-card>`;
      this._root.addEventListener("click", (ev) => this._onClick(ev));
    }
    this._subscribedEntity = null; // force resubscribe if entity changed
    this._maybeSubscribe();
  }

  set hass(hass) {
    this._hass = hass;
    const st = hass.states[this._config?.entity];
    const available = !!st && st.state !== "unavailable";
    // A reloaded entity is a new object: resubscribe when it becomes available again.
    if (available && !this._wasAvailable) this._subscribedEntity = null;
    this._wasAvailable = available;
    this._maybeSubscribe();
    this._render();
  }

  connectedCallback() {
    this._tick = setInterval(() => this._render(), 1000);
    this._maybeSubscribe();
  }

  disconnectedCallback() {
    clearInterval(this._tick);
    this._unsubscribe();
  }

  getCardSize() {
    return 1 + Math.max(1, this._visible?.length ?? 1);
  }

  static getStubConfig(hass) {
    const entity = Object.keys(hass.states).find((e) => e.startsWith("timer_list."));
    return { entity: entity ?? "timer_list.example" };
  }

  _unsubscribe() {
    if (this._unsub) {
      this._unsub.then?.((u) => u());
      this._unsub = null;
    }
    this._subscribedEntity = null;
  }

  _maybeSubscribe() {
    if (!this._hass || !this._config || !this.isConnected) return;
    if (this._subscribedEntity === this._config.entity) return;
    const st = this._hass.states[this._config.entity];
    if (!st || st.state === "unavailable") return;

    if (this._unsub) this._unsub.then?.((u) => u());
    this._subscribedEntity = this._config.entity;
    this._timers = new Map();
    this._unsub = this._hass.connection
      .subscribeMessage((msg) => this._onMessage(msg), {
        type: "timer_list/item/subscribe",
        entity_id: this._config.entity,
      })
      .catch(() => {
        this._subscribedEntity = null; // retried on next hass update
        return () => {};
      });
  }

  _onMessage(msg) {
    if (msg.type === "timers") {
      this._timers = new Map(msg.timers.map((t) => [t.timer_id, t]));
    } else if (msg.type === "change") {
      if (msg.event_type === "removed") this._timers.delete(msg.timer.timer_id);
      else this._timers.set(msg.timer.timer_id, msg.timer);
    }
    this._render();
  }

  _onClick(ev) {
    const btn = ev.target.closest("button[data-action]");
    if (!btn) return;
    this._hass.callService("timer_list", btn.dataset.action, {
      entity_id: this._config.entity,
      timer_id: btn.dataset.id,
    });
  }

  _render() {
    if (!this._hass || !this._config || !this._root) return;
    const stateObj = this._hass.states[this._config.entity];
    const content = this._root.querySelector(".card-content");
    this._root.querySelector("ha-card").header =
      this._config.title ?? stateObj?.attributes.friendly_name ?? "";

    if (!stateObj) {
      content.innerHTML = `<div class="empty">Entity not found: ${esc(this._config.entity)}</div>`;
      return;
    }

    const now = Date.now();
    const order = { active: 0, paused: 1, finished: 2, cancelled: 3 };
    const timers = [...this._timers.values()]
      .filter(
        (t) =>
          t.status === "active" ||
          (t.status === "paused" && this._config.show_paused) ||
          (t.status === "finished" && this._config.show_finished)
      )
      .map((t) => ({
        ...t,
        left:
          t.status === "active" && t.finishes_at
            ? (new Date(t.finishes_at).getTime() - now) / 1000
            : t.paused_remaining ?? 0,
      }))
      .sort((a, b) => order[a.status] - order[b.status] || a.left - b.left);
    this._visible = timers;

    if (!timers.length) {
      content.innerHTML = `<div class="empty">No active timers</div>`;
      return;
    }

    const btn = (action, id, icon, title) =>
      `<button data-action="${action}" data-id="${esc(id)}" title="${title}"><ha-icon icon="${icon}"></ha-icon></button>`;

    content.innerHTML = timers
      .map((t) => {
        let controls = "";
        if (this._config.show_controls) {
          if (t.status === "active") controls += btn("pause_timer", t.timer_id, "mdi:pause", "Pause");
          if (t.status === "paused") controls += btn("unpause_timer", t.timer_id, "mdi:play", "Resume");
          controls +=
            t.status === "finished"
              ? btn("remove_timer", t.timer_id, "mdi:close", "Remove")
              : btn("cancel_timer", t.timer_id, "mdi:stop", "Cancel");
        }
        const finished = t.status === "finished";
        return `
          <div class="timer ${t.status}">
            <div class="info">
              <div class="name">${esc(t.name ?? fmt(t.created_duration) + " timer")}</div>
              <div class="sub">${finished ? "Finished" : `of ${fmt(t.total_duration)}`}</div>
            </div>
            <div class="time">${finished ? "00:00" : fmt(t.left)}</div>
            ${controls}
          </div>`;
      })
      .join("");
  }
}

customElements.define("timer-list-card", TimerListCard);

window.customCards = window.customCards || [];
window.customCards.push({
  type: "timer-list-card",
  name: "Timer List Card",
  description: "Shows the timers of a timer_list entity with live countdowns.",
});
