# nanobot AskPanel Tool Plugin

Native nanobot 0.3.x Tool Plugin for the
[nanobot Ask Panel interaction daemon](https://github.com/yuklcool/nanobot-ask-panel). It adds
structured Human-in-the-Loop forms and a chat-scoped notes/attachments inbox without modifying
nanobot source.

The plugin exposes these LLM-visible tools:

- `ask_user_questions`: create a structured form for the current chat and wait for its terminal
	result;
- `get_panel_queue`: atomically consume notes and attachment metadata sent from the current chat's
	browser panel.

`chatId` is intentionally absent from both LLM Tool schemas. The plugin obtains routing from
nanobot's active `RequestContext`, so a model cannot choose another chat partition.

## Compatibility

- Python 3.11 or newer
- `nanobot-ai>=0.3.0,<0.4.0`
- `httpx>=0.28.0,<1.0.0`
- a running nanobot Ask Panel daemon

This plugin was implemented and loader-tested against the nanobot 0.3.0 Tool and
`RequestContext` contracts.

## Install

Install into the exact Python environment that runs nanobot:

```bash
python -m pip install .
```

For editable development with test and lint dependencies:

```bash
python -m pip install -e '.[dev]'
```

Restart the nanobot process after installation. nanobot discovers third-party tools through the
`nanobot.tools` Python entry-point group; no nanobot source edit is required.

## Configuration

The plugin reads settings when a Tool creates its HTTP client:

```bash
export ASK_PANEL_URL=http://127.0.0.1:13391/api
export ASK_PANEL_SERVICE_TOKEN=replace-with-the-daemon-token
```

| Variable | Default | Purpose |
| --- | --- | --- |
| `ASK_PANEL_URL` | `http://127.0.0.1:13391/api` | Absolute daemon API root |
| `ASK_PANEL_SERVICE_TOKEN` | empty | Bearer token matching the daemon |
| `ASK_PANEL_LONG_POLL_SECONDS` | `25` | Duration requested for each short wait |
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
ask_panel_questions -> ask_user_questions
ask_panel_queue -> get_panel_queue
```

The names on the left are Python packaging identifiers. The names on the right are the actual
Tool names registered with nanobot and presented to the model.

## Routing contract

Both tools require an active nanobot request context and a non-empty `chat_id`. The form Tool sends
this routing metadata to the daemon:

| nanobot `RequestContext` | Daemon routing field |
| --- | --- |
| `channel` | `channel` |
| `chat_id` | `chatId` |
| `sender_id` | `senderId` |
| `session_key` | `sessionKey` |
| `turn_id` | `turnId` |

Only `chatId` is required by the daemon. The remaining values are persisted for traceability and
are not exposed in the browser-safe form representation.

## `ask_user_questions`

Input example:

```json
{
	"title": "Release settings",
	"questions": [
		{"id": "name", "label": "Release name", "type": "text"},
		{
			"id": "channel",
			"label": "Channel",
			"type": "select",
			"options": ["stable", "preview"]
		},
		{
			"id": "checks",
			"label": "Required checks",
			"type": "multiselect",
			"options": ["unit", "integration"],
			"required": false
		},
		{"id": "artifact", "label": "Artifact", "type": "file", "accept": ".zip"}
	]
}
```

Supported types are `text`, `textarea`, `select`, `multiselect`, `number`, `date`, and `file`.
Fields are required by default. See the
[daemon API documentation](https://github.com/yuklcool/nanobot-ask-panel/blob/main/docs/API.md)
for the exact validation rules.

The returned JSON has one of these shapes:

```json
{"status": "answered", "answers": {"name": "v1.2.3", "channel": "stable"}}
```

```json
{"status": "cancelled", "reason": "user_cancelled"}
```

```json
{"status": "expired"}
```

nanobot awaits the Tool while the client performs repeated short long-poll requests. Transport
errors, timeouts, HTTP 408/425/429, and common temporary 5xx responses retry with bounded
exponential backoff. Form creation is deliberately not retried because replaying the POST could
create duplicate forms.

If the nanobot task is cancelled, the plugin makes a best-effort request to cancel the pending
form. If waiting fails permanently after form creation, it also attempts to cancel that form
before returning a Tool error.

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

The tests cover settings validation, HTTP errors, temporary wait retries, form cancellation,
RequestContext routing, Tool result shaping, queue isolation inputs, and missing-context errors.