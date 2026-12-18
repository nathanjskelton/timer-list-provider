# Timer List

A HACS-compatible Home Assistant integration that adds `timer_list` entities. Each entity holds an arbitrary, dynamic list of timers that you add, pause, extend and cancel at runtime. Timers survive restarts.

## Install

1. HACS → Custom repositories → add this repo as an *Integration*.
2. Install **Timer List** and restart Home Assistant.
3. Settings → Devices & services → Add integration → **Timer List**, and give the list a name (e.g. `Kitchen` → `timer_list.kitchen`).

## Entity

- **State:** `active` (any timer running), `paused`, or `idle`.
- **Attributes:** `timers` (each with `id`, `name`, `status`, `duration`, `finishes_at`, `remaining`), `count`, `active_count`, `next_finish`.

## Services (target a `timer_list` entity)

| Service | Fields |
|---|---|
| `timer_list.add_timer` | `duration`, `name?`, `timer_id?` — returns `{timer_id}` as a response |
| `timer_list.cancel_timer` | `timer_id` |
| `timer_list.pause_timer` / `resume_timer` | `timer_id` |
| `timer_list.add_time` | `timer_id`, `seconds` (negative shortens) |
| `timer_list.clear_finished` / `clear_all` | — |

```yaml
action: timer_list.add_timer
target: { entity_id: timer_list.kitchen }
data: { duration: "00:10:00", name: Pasta }
response_variable: result   # result["timer_list.kitchen"].timer_id
```

## Event

`timer_list_timer_finished` fires when a timer completes, with `entity_id`, `timer_id`, `name`, `duration`. Finished timers stay in the list until removed with `clear_finished` / `cancel_timer`.

## Lovelace card

The integration serves and registers `timer-list-card` automatically; no resource setup is needed (hard-refresh the browser after installing).

```yaml
type: custom:timer-list-card
entity: timer_list.kitchen
title: Kitchen timers     # optional
show_paused: true         # default true
show_finished: false      # default false
show_controls: true       # pause/resume/remove buttons, default true
```

Active timers show a live countdown, sorted by soonest finish.
