# Timer List Provider

A HACS-compatible Home Assistant integration that lets you create your own **timer lists**: entities of Home Assistant's built-in [`timer_list`](https://www.home-assistant.io/integrations/timer_list) platform, holding any number of dynamic timers. Timers survive restarts. A Lovelace card is bundled.

> Requires a Home Assistant version that includes the `timer_list` platform.

## Install

1. HACS → Custom repositories → add this repo as an *Integration*.
2. Install **Timer List Provider** and restart Home Assistant.
3. Settings → Devices & services → Add integration → **Timer List Provider**, and name the list (e.g. `Kitchen` → `timer_list.kitchen`).

## Using timers

Everything is done through the core `timer_list` actions, which target the entity:

```yaml
action: timer_list.create_timer
target: { entity_id: timer_list.kitchen }
data: { duration: "00:10:00", name: Pasta }
```

Also available: `pause_timer`, `unpause_timer`, `cancel_timer`, `finish_timer`, `add_time`, `subtract_time`, `remove_timer`, `get_timers` (see the core docs). The entity state is the number of active timers. Finished and cancelled timers are archived (the 10 most recent are kept) until removed.

## Lovelace card

The integration serves and registers `timer-list-card` automatically; hard-refresh the browser after installing.

```yaml
type: custom:timer-list-card
entity: timer_list.kitchen
title: Kitchen timers     # optional
show_paused: true         # default true
show_finished: false      # default false
show_controls: true       # pause/resume/cancel buttons, default true
```
