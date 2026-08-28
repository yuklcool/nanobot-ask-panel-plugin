# A2UI complete conversation test

This scenario verifies the whole interactive turn: nanobot chooses `render_a2ui`, the UI is routed
to the active chat, the Tool pauses, the user clicks, and the structured Action resumes nanobot.
It also verifies that a user who never clicks cannot block the agent forever.

## 1. Prerequisites

1. Run the latest `nanobot-ask-panel` `main` and configure the same
   `ASK_PANEL_SERVICE_TOKEN` in the daemon and nanobot process.
2. Reinstall this plugin from `main` into the exact Python environment that runs nanobot, then
   restart nanobot. Entry-point changes are read at process startup.
3. Run Vanna from `codex/ask-panel-websocket-test` and open one chat so its AskPanel WebSocket is
   subscribed with the same `chatId` as nanobot's `RequestContext`.
4. Confirm plugin discovery. Only these two entries should be printed:

   ```text
   ask_panel_queue -> get_panel_queue
   ask_panel_a2ui -> render_a2ui
   ```

## 2. Reliable trigger prompt

Send this exact message in the Vanna chat:

```text
不要只用 Markdown。请调用 render_a2ui，在当前聊天中显示一个确认卡片，内容为“是否继续分析示例道路的离线设备？”，提供“继续分析”按钮，并等待我点击后再继续。等待时间设置为 60 秒。
```

For consistent behavior across conversations, install
[`skills/render-a2ui/SKILL.md`](../skills/render-a2ui/SKILL.md) in the Nanobot workspace. Its
frontmatter lets Nanobot discover the full Markdown/A2UI routing policy when recommendations,
choices, confirmations, or structured input are needed. The following is only the compact core
rule:

```text
当用户明确要求按钮、表单、卡片或确认操作时，必须调用 render_a2ui；不要使用 Markdown 文本模拟按钮。普通解释继续使用 Markdown。
```

## 3. Expected Tool call

The model should call `render_a2ui` with a trusted Basic Catalog stream similar to:

```json
{
  "messages": [
    {
      "version": "v0.9.1",
      "createSurface": {
        "surfaceId": "conversation-confirmation",
        "catalogId": "https://a2ui.org/specification/v0_9/catalogs/basic/catalog.json",
        "sendDataModel": true
      }
    },
    {
      "version": "v0.9.1",
      "updateComponents": {
        "surfaceId": "conversation-confirmation",
        "components": [
          {"id": "root", "component": "Column", "children": ["title", "continue"]},
          {"id": "title", "component": "Text", "text": "是否继续分析示例道路的离线设备？"},
          {
            "id": "continue",
            "component": "Button",
            "child": "continue-label",
            "action": {
              "event": {
                "name": "continue_analysis",
                "context": {"road": "示例道路"}
              }
            }
          },
          {"id": "continue-label", "component": "Text", "text": "继续分析"}
        ]
      }
    }
  ],
  "wait_for_action": true,
  "action_timeout_seconds": 60,
  "replace": false
}
```

Expected behavior before the click:

- AskPanel persists an `active` Surface for the current `chatId` and emits `a2ui:created`.
- Vanna inserts the card into the current Nanobot timeline.
- The `render_a2ui` Tool remains pending; nanobot must not invent the user's decision.

## 4. Click result

Click **继续分析**. Vanna sends an `a2ui_action` WebSocket command. AskPanel atomically changes
`active -> actioned`, wakes the waiting Tool, and the Tool returns data shaped like:

```json
{
  "status": "actioned",
  "surfaceId": "conversation-confirmation",
  "action": {
    "name": "continue_analysis",
    "surfaceId": "conversation-confirmation",
    "sourceComponentId": "continue",
    "timestamp": "2026-08-27T05:00:00.000Z",
    "context": {"road": "示例道路"}
  },
  "dataModel": {"version": "v0.9.1", "surfaces": {}}
}
```

Nanobot should then continue the same turn using `action.name` and `action.context`, for example by
running the requested SQL/MCP analysis and returning its normal Markdown result.

## 5. No-click timeout test

Repeat the prompt but do not click. After 60 seconds:

1. The plugin reaches its overall action deadline.
2. It calls the authenticated Surface cancellation endpoint.
3. AskPanel changes `active -> cancelled`, persists it, and emits `a2ui:cancelled` to Vanna.
4. Vanna leaves the card visible but disables further interaction.
5. The Tool resumes nanobot with:

   ```json
   {"status":"timed_out","surfaceId":"conversation-confirmation","timeoutSeconds":60}
   ```

Nanobot should tell the user that the operation timed out and invite them to request the action
again. To reuse the same `surfaceId`, publish the complete stream with `replace=true`; this starts
a new interaction record while the timed-out record remains visible in chat history.

The environment default is `ASK_PANEL_A2UI_ACTION_TIMEOUT_SECONDS=300`. A Tool call can override it
from 5 to 3600 seconds. `ASK_PANEL_LONG_POLL_SECONDS=25` controls only each HTTP long-poll window;
those short windows repeat until an Action, cancellation, deletion, or the overall deadline.

## 6. Automated checks

Run the plugin suite:

```bash
python -m pytest -q
```

`tests/test_a2ui_conversation.py` verifies the publish/pause/click/resume sequence, while the timeout
tests verify cancellation and the structured `timed_out` result.
