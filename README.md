# nanobot AskPanel Tool Plugin

Native nanobot 0.3.x Tool Plugin for the
[nanobot Ask Panel interaction daemon](https://github.com/yuklcool/nanobot-ask-panel). It provides
a separate A2UI v0.9.1 output channel for interactive UI plus a chat-scoped notes/attachments inbox
without modifying nanobot source. Ordinary nanobot answers remain Markdown.

The plugin exposes these LLM-visible tools:

- `get_panel_queue`: atomically consume notes and attachment metadata sent from the current chat's
	browser panel;
- `render_a2ui`: publish trusted Basic Catalog A2UI messages into the current chat and optionally
	wait for one structured user Action.

`chatId` is intentionally absent from all LLM Tool schemas. The plugin obtains routing from
nanobot's active `RequestContext`, so a model cannot choose another chat partition.

## Requirements

- Python 3.11 or newer
- `nanobot-ai>=0.3.0,<0.4.0`
- `httpx>=0.28.0,<1.0.0`
- a running nanobot Ask Panel daemon

This plugin was implemented and loader-tested against the nanobot 0.3.0 Tool and
`RequestContext` contracts.

Install the plugin into the exact Python environment that runs nanobot. For example, activate the
same virtual environment before running `pip`. If nanobot runs in a container, install the plugin
inside that container or add the installation to the image build; installing it only on the host
does not make it available in the container.

## Install

Clone the repository, enter it, and install the package:

```bash
git clone https://github.com/yuklcool/nanobot-ask-panel-plugin.git
cd nanobot-ask-panel-plugin
python -m pip install .
```

For editable development, install the package with its test and lint dependencies instead:

```bash
python -m pip install -e '.[dev]'
```

Set the variables described in [Configuration](#configuration), then restart the nanobot process.
nanobot discovers third-party tools through the `nanobot.tools` Python entry-point group; no
nanobot source edit is required.

Confirm that the package is installed in the active environment:

```bash
python -m pip show nanobot-ask-panel
```

## Configuration

The plugin reads settings when a Tool creates its HTTP client:

```bash
export ASK_PANEL_URL=http://127.0.0.1:13391/api
export ASK_PANEL_SERVICE_TOKEN=replace-with-the-daemon-token
export ASK_PANEL_A2UI_ACTION_TIMEOUT_SECONDS=300
```

| Variable | Default | Purpose |
| --- | --- | --- |
| `ASK_PANEL_URL` | `http://127.0.0.1:13391/api` | Absolute daemon API root |
| `ASK_PANEL_SERVICE_TOKEN` | empty | Bearer token matching the daemon |
| `ASK_PANEL_LONG_POLL_SECONDS` | `25` | Duration requested for each short wait |
| `ASK_PANEL_A2UI_ACTION_TIMEOUT_SECONDS` | `300` | Overall seconds to wait for a user A2UI Action |
| `ASK_PANEL_RETRY_DELAY_SECONDS` | `1` | Initial retry delay after a temporary wait failure |
| `ASK_PANEL_MAX_RETRY_DELAY_SECONDS` | `10` | Maximum exponential retry delay |

All duration settings must be positive, and the maximum delay cannot be less than the initial
delay. The daemon caps each wait with its own `ASK_PANEL_WAIT_TIMEOUT` setting. Keep the plugin
long-poll value at or below that server setting to avoid unnecessary empty wait cycles.

The project includes `.env.example` as a reference, but the plugin does not load `.env` itself.
Set these variables in the process manager or shell that starts nanobot.

## Verify loader discovery

List this distribution's entry points:

```bash
python - <<'PY'
from importlib.metadata import entry_points

for entry_point in entry_points(group="nanobot.tools"):
    if entry_point.dist.name == "nanobot-ask-panel":
        tool = entry_point.load()()
        print(entry_point.name, "->", tool.name)
PY
```

Expected output:

```text
ask_panel_queue -> get_panel_queue
ask_panel_a2ui -> render_a2ui
```

The names on the left are Python packaging identifiers. The names on the right are the actual
Tool names registered with nanobot and presented to the model.

## Nanobot agent skill

The repository includes a Nanobot skill that defines when an agent should use normal Markdown and
when it should call `render_a2ui`:

- [`skills/render-a2ui/SKILL.md`](skills/render-a2ui/SKILL.md)

Install it into the Nanobot workspace as `skills/render-a2ui/SKILL.md`. The skill requires normal
answers, analysis, evidence, and final summaries to remain Markdown. It routes actionable
recommendations, choices, confirmations, and structured input to A2UI, including the correct
`wait_for_action` and interaction-history behavior.

## Uninstall

Use the same Python interpreter or activated virtual environment that runs nanobot:

```bash
python -m pip uninstall nanobot-ask-panel
```

Confirm that the package is no longer installed:

```bash
python -m pip show nanobot-ask-panel
```

`pip show` should report `Package(s) not found`. Restart nanobot so the removed entry points are no
longer present in the running process. You can also remove the `ASK_PANEL_*` variables from the
nanobot process configuration if they are no longer used.

Uninstalling this plugin does not remove forms, queue entries, or uploaded files stored by the
AskPanel daemon. Manage that data separately on the daemon host when required.

## Routing contract

All tools require an active nanobot request context and a non-empty `chat_id`. Interactive tools
send this routing metadata to the daemon:

| nanobot `RequestContext` | Daemon routing field |
| --- | --- |
| `channel` | `channel` |
| `chat_id` | `chatId` |
| `sender_id` | `senderId` |
| `session_key` | `sessionKey` |
| `turn_id` | `turnId` |

Only `chatId` is required by the daemon. The remaining values are persisted for traceability and
are not exposed in browser-safe form or A2UI representations.

## Legacy `ask_user_questions` implementation (not registered)

Version 0.2.0 intentionally removed the `ask_panel_questions` entry point. Nanobot therefore does
not discover or present `ask_user_questions` to the model. Its implementation and the daemon form
API remain in the source only so the feature can be restored later without a data migration.

## `render_a2ui`

Use this Tool only for UI that benefits from structure or interaction. Keep explanations in the
normal Markdown response. New surfaces use A2UI v0.9.1, start with `createSurface`, and use the
official trusted Basic Catalog:

```json
{
  "messages": [
    {
      "version": "v0.9.1",
      "createSurface": {
        "surfaceId": "offline-devices",
        "catalogId": "https://a2ui.org/specification/v0_9/catalogs/basic/catalog.json",
        "sendDataModel": true
      }
    },
    {
      "version": "v0.9.1",
      "updateComponents": {
        "surfaceId": "offline-devices",
        "components": [
          {"id": "root", "component": "Column", "children": ["title", "inspect"]},
          {"id": "title", "component": "Text", "text": "发现 12 个离线设备"},
          {
            "id": "inspect",
            "component": "Button",
            "child": "inspect-label",
            "action": {"event": {"name": "inspect_devices", "context": {"road": "海八路"}}}
          },
          {"id": "inspect-label", "component": "Text", "text": "查看设备"}
        ]
      }
    }
  ],
  "wait_for_action": true,
  "action_timeout_seconds": 300,
  "replace": false
}
```

`wait_for_action=false` returns immediately with `{"status":"rendered",...}`. With
`wait_for_action=true`, the Tool long-polls until the renderer returns one standard A2UI Action or
the overall action deadline is reached:

```json
{
  "status": "actioned",
  "surfaceId": "offline-devices",
  "action": {
    "name": "inspect_devices",
    "surfaceId": "offline-devices",
    "sourceComponentId": "inspect",
    "timestamp": "...",
    "context": {"road": "海八路"}
  },
  "dataModel": {"version": "v0.9.1", "surfaces": {}}
}
```

Append updates omit `createSurface`; set `replace=true` to start a new interaction instance when
reusing a `surfaceId`. The previous interaction and its terminal result remain visible in chat.
If the nanobot turn is cancelled while waiting, the plugin makes a best-effort surface cancellation.
If the user does not act within `action_timeout_seconds` (or the 300-second environment default),
the plugin cancels the Surface and returns:

```json
{"status":"timed_out","surfaceId":"offline-devices","timeoutSeconds":300}
```

The 25-second long-poll setting is only one HTTP wait window; it is not the user deadline. See
[the complete conversation test](docs/A2UI-CONVERSATION-TEST.md) for a trigger prompt, expected
Tool call, click return, and no-click timeout scenario.

## `get_panel_queue`

This Tool takes no parameters. It consumes only rows for the current context's `chat_id`, and each
row is returned at most once. Results use one of these shapes:

```json
{"status": "empty", "items": []}
```

```json
{
	"status": "items",
	"items": [
		{"id": "queue_...", "type": "text", "text": "continue", "createdAt": "..."},
		{
			"id": "queue_...",
			"type": "image",
			"originalName": "screen.png",
			"mimeType": "image/png",
			"size": 12345,
			"diskPath": "/persistent/uploads/random-name",
			"createdAt": "..."
		}
	]
}
```

The daemon stores uploads and returns metadata rather than embedding file bytes in the Tool result.
If nanobot and the daemon run in different containers or hosts, provide shared storage or another
authenticated transfer mechanism. A daemon-local `diskPath` is not automatically readable from
the nanobot process.

## Security notes

- Use the same long random service token in the daemon and nanobot process.
- Use HTTPS for a non-loopback daemon URL.
- Treat `chatId` as routing metadata, not user authentication.
- Do not expose the complete panel to untrusted users without authenticated ingress.
- Keep service tokens out of the repository; `.env` is ignored.

## Test and build

```bash
python -m pytest -q
ruff check .
python -m pip wheel . --no-deps --wheel-dir dist
```

The tests cover entry-point registration, settings validation, HTTP errors, temporary wait retries,
form/A2UI cancellation, the overall no-click deadline, RequestContext routing, a complete paused
conversation and Action return, queue isolation inputs, and missing-context errors.
