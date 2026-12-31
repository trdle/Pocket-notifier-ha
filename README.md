# PocketNotifier for Home Assistant

[![HACS](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://github.com/hacs/integration)

Send notifications from Home Assistant to your iPhone, iPad and Android devices
with [PocketNotifier](https://pocketnotifier.vanmo.se). Add pictures, buttons
that run your automations, and progress bars that update in place.

```yaml
action: pocketnotifier.send
target:
  entity_id: notify.living_room
data:
  title: Doorbell
  message: Someone is at the door
  image: "{{ state_attr('camera.front_door', 'entity_picture') }}"
  actions:
    - label: Unlock
      webhook: unlock-front-door-8f3k2v
```

- [Requirements](#requirements)
- [Install](#install)
- [Set up](#set-up)
- [Send a notification](#send-a-notification)
- [Fields](#fields)
- [Examples](#examples)
- [Addresses the phone can reach](#addresses-the-phone-can-reach)
- [Upgrade from version 1](#upgrade-from-version-1)
- [Troubleshooting](#troubleshooting)

## Requirements

- Home Assistant 2025.10 or later.
- A PocketNotifier account, and the app on at least one phone or tablet.
- Version 2.0 or later of the app for pictures, buttons, replacing and progress.
  Older versions show the title and message.

## Install

1. In [HACS](https://hacs.xyz), open the three-dot menu and choose **Custom
   repositories**.
2. Add `https://github.com/trdle/Pocket-notifier-ha` with the type
   **Integration**.
3. Search for **PocketNotifier**, download it, and restart Home Assistant.

To install without HACS, copy `custom_components/pocketnotifier` into the
`custom_components` folder of your Home Assistant configuration and restart.

## Set up

PocketNotifier sorts notifications into groups. Each group has its own API key,
and you choose its icon, color and sound in the app.

1. In the PocketNotifier app or on
   [the website](https://pocketnotifier.vanmo.se), create a group and copy its
   API key. It starts with `pn_`.
2. In Home Assistant, go to **Settings > Devices & services > Add integration**
   and choose **PocketNotifier**.
3. Enter a name and the API key. The name becomes the name of the action:
   `Living Room` gives `notify.living_room`.

The key is checked when you submit, without sending anything to your phone.
Repeat the steps for each group you want to use.

To change the name or the key later, open the three-dot menu of the group under
**Settings > Devices & services > PocketNotifier** and choose **Reconfigure**.

## Send a notification

To try it, go to the **Actions** tab of the developer tools, choose
**PocketNotifier: Send a notification**, pick your group as the target, and
press **Perform action**.

There are three ways to send:

| Action | Use it for |
| --- | --- |
| `pocketnotifier.send` | Everything. All fields have a form in the automation editor. |
| `notify.<name>` | Automations and blueprints that expect a classic notify action. The extra fields go under a second `data`. |
| `notify.send_message` | A plain title and message, to several notify entities at once. |

The same notification with the first two:

```yaml
action: pocketnotifier.send
target:
  entity_id: notify.living_room
data:
  title: Alarm
  message: Motion while armed
  priority: urgent
```

```yaml
action: notify.living_room
data:
  title: Alarm
  message: Motion while armed
  data:
    priority: urgent
```

## Fields

`pocketnotifier.send` needs a `title` or a `message`. `notify.<name>` always
needs a `message`. Everything else is optional.

| Field | What it does |
| --- | --- |
| `title` | The first line, up to 200 characters. |
| `message` | The text, up to 2,000 characters. |
| `priority` | `quiet`, `normal` or `urgent`. See [below](#priority). |
| `url` | Opens when the notification is tapped. |
| `image` | The address of a picture: `https`, or `http` on your own network. |
| `actions` | Up to three buttons. See [below](#buttons). |
| `tag` | Replaces the earlier notification from the same group with the same tag. Up to 64 characters. |
| `progress` | A progress bar, from 0 to 100. Needs a `tag`. |

`url`, `image` and the address of a button can be a path on your Home Assistant,
such as `/lovelace/cameras`. The integration adds the rest of the address.

### Priority

| Priority | iPhone and iPad | Android |
| --- | --- | --- |
| `quiet` | No sound or banner | No sound or banner |
| `normal` | Banner and sound | Banner and sound |
| `urgent` | Time Sensitive: gets through Focus and scheduled summaries | An alarm: sounds even on silent, and gets through Do Not Disturb if alarms are allowed |

`true` means `urgent` and `false` means `normal`.

### Buttons

Each button has a `label` of up to 40 characters, and either a `webhook` or a
`url`.

| Field | What it does |
| --- | --- |
| `webhook` | Runs the automation that has a webhook trigger with this ID. |
| `url` | The address to use instead of a webhook. |
| `method` | For a `url`: `open` (default) opens it on the phone, `get` and `post` call it in the background. |
| `body` | Text, or a mapping sent as JSON, for a `webhook` or `post`. Up to 1,000 bytes. |

## Examples

### A doorbell with a picture and an unlock button

The first automation sends the notification:

```yaml
alias: Doorbell
triggers:
  - trigger: state
    entity_id: binary_sensor.doorbell
    to: "on"
actions:
  - action: pocketnotifier.send
    target:
      entity_id: notify.living_room
    data:
      title: Doorbell
      message: Someone is at the door
      image: "{{ state_attr('camera.front_door', 'entity_picture') }}"
      url: /lovelace/cameras
      tag: doorbell
      actions:
        - label: Unlock
          webhook: unlock-front-door-8f3k2v
```

The second runs when you press the button. Its notification has the same `tag`,
so it replaces the first one:

```yaml
alias: Unlock from the notification
triggers:
  - trigger: webhook
    webhook_id: unlock-front-door-8f3k2v
    allowed_methods:
      - POST
    local_only: false
actions:
  - action: lock.unlock
    target:
      entity_id: lock.front_door
  - action: pocketnotifier.send
    target:
      entity_id: notify.living_room
    data:
      title: The door is unlocked
      tag: doorbell
```

> [!IMPORTANT]
> Anyone who knows a webhook ID can run its automation. Use a long, random ID of
> your own instead of the one shown here. Keep `local_only: true` if the button
> only has to work at home.

The link to a camera picture stops working after a few minutes, so an older
notification may lose its picture.

### Follow the washing machine

Each update moves the same progress bar, on the lock screen on iPhone and as an
ongoing notification on Android. `100`, or a notification with the same tag and
no `progress`, finishes it.

```yaml
alias: Washing machine progress
triggers:
  - trigger: state
    entity_id: sensor.washing_machine_progress
conditions:
  - condition: template
    value_template: "{{ trigger.to_state.state | is_number }}"
actions:
  - action: pocketnotifier.send
    target:
      entity_id: notify.living_room
    data:
      title: Washing machine
      message: "{{ 'Done' if trigger.to_state.state | float >= 100 else 'Running' }}"
      tag: washing-machine
      progress: "{{ trigger.to_state.state }}"
```

Every update counts as a notification. The free plan has 100 a month, so send
one every 10 or 20 percent rather than for every change.

### An alert that clears itself

```yaml
alias: Freezer door
triggers:
  - trigger: state
    entity_id: binary_sensor.freezer_door
    to: "on"
    for: "00:05:00"
actions:
  - action: pocketnotifier.send
    target:
      entity_id: notify.living_room
    data:
      title: The freezer is open
      message: It has been open for five minutes.
      priority: urgent
      tag: freezer
  - wait_for_trigger:
      - trigger: state
        entity_id: binary_sensor.freezer_door
        to: "off"
  - action: pocketnotifier.send
    target:
      entity_id: notify.living_room
    data:
      title: The freezer is closed
      priority: quiet
      tag: freezer
```

## Addresses the phone can reach

The phone itself loads the picture and calls the button's address, so it has to
be able to reach your Home Assistant. Set the addresses under **Settings >
System > Network**. The integration uses the external one if there is one, and
the local one otherwise.

| | With an external `https` address | With only a local `http` address |
| --- | --- | --- |
| Pictures from Home Assistant | Work anywhere | Work on your home network |
| Buttons | Work anywhere, if the webhook has `local_only: false` | Work on your home network |
| Links | Work anywhere | Work on your home network |

Pictures from other `https` addresses work either way. Pictures from an `http`
address, such as a camera, need an IP address, a name without dots or a name
ending in `.local`. Away from home the notification arrives without the picture.

## Upgrade from version 1

Your groups and automations keep working. What is different:

- Home Assistant 2025.10 or later is required.
- Each group also has a notify entity, which `pocketnotifier.send` and
  `notify.send_message` use.
- The API key is checked when you add a group.
- Removing a group removes its `notify` action at once, without a restart.

## Troubleshooting

| Problem | What to do |
| --- | --- |
| The API key is not recognized | Copy the whole key again, including `pn_`. If a key stops working later, Home Assistant asks for a new one under **Settings > Devices & services**. |
| "Free plan limit reached" | The free plan has 100 notifications a month. The count starts over on the 1st. |
| "Too many notifications in a short time" | Send updates less often. |
| Sent without an error, but nothing on the phone | Check that the phone is signed in to the same account and that notifications are allowed for the app. |
| No picture | Open the address in the phone's browser with Wi-Fi off. If it does not load there, the app cannot load it either. Home Assistant's log says so when a picture was left out because of its address. |
| A button does nothing | Check that the webhook ID is the same in both automations, that the trigger allows `POST`, and that `local_only` is `false` if you are away from home. |

Failed notifications are explained in the trace of the automation and under
**Settings > System > Logs**.

Report problems and ideas in
[the issue tracker](https://github.com/trdle/Pocket-notifier-ha/issues).

## Development

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements_test.txt
pytest
```

The tests use made-up answers and send nothing to the service.

## License

[MIT](LICENSE)
