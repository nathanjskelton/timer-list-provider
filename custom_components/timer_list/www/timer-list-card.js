/* Timer List Card - lists the timers of a timer_list entity with live countdowns. */

const fmt = (totalSeconds) => {
  const s = Math.max(0, Math.ceil(totalSeconds));
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const sec = s % 60;
  const pad = (n) => String(n).padStart(2, "0");
  return h > 0 ? `${h}:${pad(m)}:${pad(sec)}` : `${pad(m)}:${pad(sec)}`;
};

class TimerListCard extends HTMLElement {
  setConfig(config) {
    if (!config.entity) throw new Error("'entity' is required");
    this._config = {
      show_finished: false,
      show_paused: true,
      show_controls: true,
      ...config,
    };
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
  }

  set hass(hass) {
    this._hass = hass;
    this._render();
  }

  connectedCallback() {
    this._tick = setInterval(() => this._render(), 1000);
  }

  disconnectedCallback() {
    clearInterval(this._tick);
  }

  getCardSize() {
    return 1 + (this._visible?.length ?? 1);
  }

  static getStubConfig(hass) {
    const entity = Object.keys(hass.states).find((e) => e.startsWith("timer_list."));
    return { entity: entity ?? "timer_list.example" };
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
    const card = this._root.querySelector("ha-card");
    card.header = this._config.title ?? stateObj?.attributes.friendly_name ?? "";

    if (!stateObj) {
      content.innerHTML = `<div class="empty">Entity not found: ${this._config.entity}</div>`;
      return;
    }

    const now = Date.now();
    const timers = (stateObj.attributes.timers ?? []).filter(
      (t) =>
        t.status === "active" ||
        (t.status === "paused" && this._config.show_paused) ||
        (t.status === "finished" && this._config.show_finished)
    );
    this._visible = timers;

    if (!timers.length) {
      content.innerHTML = `<div class="empty">No active timers</div>`;
      return;
    }

    const esc = (s) =>
      String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
    const controls = this._config.show_controls;

    content.innerHTML = timers
      .map((t) => {
        const remaining =
          t.status === "active"
            ? (new Date(t.finishes_at).getTime() - now) / 1000
            : t.remaining ?? 0;
        const toggle =
          t.status === "active"
            ? `<button data-action="pause_timer" data-id="${esc(t.id)}" title="Pause"><ha-icon icon="mdi:pause"></ha-icon></button>`
            : t.status === "paused"
            ? `<button data-action="resume_timer" data-id="${esc(t.id)}" title="Resume"><ha-icon icon="mdi:play"></ha-icon></button>`
            : "";
        const cancel = `<button data-action="cancel_timer" data-id="${esc(t.id)}" title="Remove"><ha-icon icon="mdi:close"></ha-icon></button>`;
        return `
          <div class="timer ${t.status}">
            <div class="info">
              <div class="name">${esc(t.name)}</div>
              <div class="sub">${t.status === "finished" ? "Finished" : `of ${fmt(t.duration)}`}</div>
            </div>
            <div class="time">${t.status === "finished" ? "00:00" : fmt(remaining)}</div>
            ${controls ? toggle + cancel : ""}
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
