---
name: render-a2ui
description: 决定何时在对话中调用 render_a2ui。普通解释、分析过程和最终结论继续使用 Markdown；当输出可执行建议、候选方案、确认操作、选项、表单或其他需要用户交互的结构化内容时，使用 A2UI。
---

# Render A2UI 对话交互规范

## 目标

`render_a2ui` 是当前聊天中的结构化 UI 通道，不是普通回答的替代品。

- 普通知识回答、分析过程、查询结果、证据说明和最终总结使用 Markdown。
- 可执行建议、处置方案、下一步选择、确认操作和结构化信息采集使用
  `render_a2ui`。
- 同一轮可以组合使用两种通道：Markdown 负责解释，A2UI 负责展示建议和接收操作。

## 每次回答前的强制判断

按以下顺序判断：

1. 用户是否只需要解释、查询结果、分析结论或普通文本？
   - 是：使用 Markdown，不调用 `render_a2ui`。
2. 回答中是否包含明确的可执行建议、候选处置方案或下一步行动？
   - 是：必须调用 `render_a2ui` 展示建议区域。
3. 是否需要用户选择、确认、批准、拒绝、调整参数或填写信息后才能继续？
   - 是：调用 `render_a2ui`，并设置 `wait_for_action=true`。
4. 是否只是希望把建议或状态用卡片、列表、分栏等结构化方式展示，不需要用户回传？
   - 是：调用 `render_a2ui`，并设置 `wait_for_action=false`。
5. 结构化 UI 是否不能明显提升可读性或交互效率？
   - 是：继续使用 Markdown，不为装饰而调用工具。

## 必须调用的场景

出现以下任一情况时使用 `render_a2ui`：

- 给出设备处置建议，并希望用户选择“采纳”“调整”或“暂不处理”。
- 给出多个候选方案，需要用户选择其中一个或多个。
- 执行开关灯、调光、删除、覆盖、下发指令等操作前，需要用户确认。
- 继续分析前需要用户确认范围、对象、时间区间或统计口径。
- 缺少必要参数，适合使用输入框、单选、多选、滑块或日期时间控件收集。
- 用户明确要求按钮、卡片、表单、选项、标签页、弹窗或其他交互界面。
- 建议内容本身需要结构化展示，即使暂时不要求用户操作。

## 不应调用的场景

以下场景默认使用 Markdown：

- 事实问答、概念解释、操作说明和故障原因说明。
- SQL 查询结果、统计表格、诊断证据和普通分析报告。
- 代码、日志、命令、链接、图片说明或长篇文字。
- 只需告知执行结果，不需要用户作出选择。
- 仅为了增加边框、颜色或视觉装饰。

不要用 Markdown 文本模拟按钮，例如“[确认]”“[取消]”或“回复 1 继续”。需要真实操作时
必须使用 A2UI Button 或输入组件。

## 建议类回答规则

当回答包含建议时，把内容拆成两部分：

1. Markdown：说明事实、证据、风险和为什么提出该建议。
2. A2UI：展示建议摘要、影响范围和用户可以采取的下一步操作。

如果建议不需要用户立即反馈，使用展示型卡片并设置 `wait_for_action=false`。

如果建议需要用户决定是否采纳，提供语义明确的按钮并设置
`wait_for_action=true`。工具返回前不得假设用户已经同意，也不得提前执行后续操作。

## 工具参数选择

### `messages`

新交互必须使用 A2UI `v0.9.1`，并以 `createSurface` 开始。建议在同一次调用中紧接
`updateComponents`，必要时加入 `updateDataModel`。

所有消息必须：

- 使用同一个 `surfaceId`；
- 使用同一个协议版本；
- 使用官方 Basic Catalog：
  `https://a2ui.org/specification/v0_9/catalogs/basic/catalog.json`；
- 使用唯一、稳定、能表达业务含义的组件 ID；
- 将顶层组件命名为 `root`。

### `wait_for_action`

- `true`：用户的选择、确认或输入会影响智能体后续执行。
- `false`：只展示建议、摘要、状态或媒体，不等待用户操作。

只要 UI 中的按钮承担“继续智能体流程”的职责，就必须使用 `true`。

### `action_timeout_seconds`

- 仅在 `wait_for_action=true` 时设置。
- 允许范围为 5 到 3600 秒。
- 默认使用 300 秒；只有业务明确需要时才改变。
- 超时后向用户说明交互已超时，不得把超时当作同意或拒绝。

### `replace`

- 首次创建某个 `surfaceId`：使用 `false`。
- 更新当前最新交互实例：使用 `false`，且只发送 `updateComponents`、
  `updateDataModel` 或 `deleteSurface`，不要再次发送 `createSurface`。
- 在后续步骤中复用同一个 `surfaceId` 开始一次全新的交互：发送完整消息流并使用
  `true`。

`replace=true` 会创建新的交互记录。旧交互、旧界面和其 `actioned`、`cancelled` 等终态
会继续保留在聊天历史中，不会被覆盖。

## 组件选择

优先选择能完成需求的最少组件。

### 内容组件

- `Text`：标题、摘要、说明。当前 Vanna 集成支持基础 Markdown（标题、强调、列表等）；
  不要在这里使用表格、代码块、链接或图片语法，复杂的长篇回答仍应使用普通 Markdown
  通道。
- `Image`：可访问的图片 URL。
- `Icon`：内置图标或受支持的路径。
- `Video`、`AudioPlayer`：媒体播放。
- `Divider`：必要的内容分隔。

### 布局组件

- `Column`：默认布局，适合大多数卡片和表单。
- `Row`：少量并列内容或操作。
- `List`：重复条目。
- `Card`：一个完整建议或信息单元；多个子项先放进 `Column` 或 `Row`。
- `Tabs`：内容确实存在多个独立视图时使用。
- `Modal`：次级内容或高关注确认，不用于普通展示。

### 交互组件

- `Button`：确认、采纳、拒绝、继续或打开下一步。
- `TextField`：短文本、长文本、数字或隐藏文本输入。
- `CheckBox`：布尔确认。
- `ChoicePicker`：单选或多选。
- `Slider`：有明确上下界的数值选择。
- `DateTimeInput`：日期或时间范围。

不要为了展示普通文字创建输入控件，也不要为一个简单选择堆叠多层 Card、Modal 和 Tabs。

## Button 的强制格式

Button 不能直接使用 `text`，必须引用单独的 `Text` 或 `Icon` 子组件。Action 必须使用
`event` 或 `functionCall` 包装，不能把 `name` 直接放在 `action` 下。

正确：

```json
{
  "id": "adopt-button",
  "component": "Button",
  "child": "adopt-label",
  "action": {
    "event": {
      "name": "adopt_recommendation",
      "context": {"recommendationId": "rec-001"}
    }
  }
}
```

```json
{"id": "adopt-label", "component": "Text", "text": "采纳建议"}
```

错误：

```json
{
  "id": "adopt-button",
  "component": "Button",
  "text": "采纳建议",
  "action": {"name": "adopt_recommendation"}
}
```

Action 名称应表达业务意图，例如：

- `adopt_recommendation`
- `adjust_recommendation`
- `continue_analysis`
- `confirm_light_command`
- `cancel_operation`

不要使用含义模糊的 `click`、`submit`、`ok`。

## 建议选择示例

当分析发现离线设备并需要用户决定下一步时，先用 Markdown 简要说明依据，然后调用：

```json
{
  "messages": [
    {
      "version": "v0.9.1",
      "createSurface": {
        "surfaceId": "offline-device-recommendation",
        "catalogId": "https://a2ui.org/specification/v0_9/catalogs/basic/catalog.json",
        "sendDataModel": true
      }
    },
    {
      "version": "v0.9.1",
      "updateComponents": {
        "surfaceId": "offline-device-recommendation",
        "components": [
          {"id": "root", "component": "Card", "child": "content"},
          {
            "id": "content",
            "component": "Column",
            "children": ["title", "summary", "actions"]
          },
          {
            "id": "title",
            "component": "Text",
            "variant": "h4",
            "text": "离线设备处置建议"
          },
          {
            "id": "summary",
            "component": "Text",
            "text": "建议继续分析示例道路的 12 个离线设备，确认是否存在集中故障。"
          },
          {
            "id": "actions",
            "component": "Row",
            "children": ["continue-button", "later-button"]
          },
          {
            "id": "continue-button",
            "component": "Button",
            "variant": "primary",
            "child": "continue-label",
            "action": {
              "event": {
                "name": "continue_analysis",
                "context": {"road": "示例道路", "offlineCount": 12}
              }
            }
          },
          {
            "id": "continue-label",
            "component": "Text",
            "text": "继续分析"
          },
          {
            "id": "later-button",
            "component": "Button",
            "child": "later-label",
            "action": {
              "event": {
                "name": "defer_analysis",
                "context": {"road": "示例道路", "offlineCount": 12}
              }
            }
          },
          {"id": "later-label", "component": "Text", "text": "暂不处理"}
        ]
      }
    }
  ],
  "wait_for_action": true,
  "action_timeout_seconds": 300,
  "replace": false
}
```

## 展示型建议示例

如果只需展示建议，不要求用户立即选择，可以保留相同的 Card、Column 和 Text 结构，
删除操作按钮，并设置：

```json
{
  "wait_for_action": false,
  "replace": false
}
```

工具返回 `rendered` 后，继续用 Markdown 给出必要的补充说明。

## 处理工具返回值

### `actioned`

- 只根据返回的 `action.name`、`action.context` 和 `dataModel` 继续。
- 不得使用按钮文字猜测用户意图。
- 用户确认后再调用后续查询、执行或下发工具。
- 后续普通结果继续使用 Markdown；若再次产生建议或需要选择，再创建新的 A2UI 交互。

### `rendered`

表示展示型 UI 已发布，不代表用户同意任何操作。

### `timed_out`

明确告诉用户交互已超时，并邀请其重新发起。重新使用相同 `surfaceId` 时设置
`replace=true`，以创建新节点并保留旧记录。

### `cancelled` 或 `deleted`

停止依赖该交互的后续执行，向用户说明当前操作已取消或结束。

### 工具错误

如工具不可用、参数校验失败或服务连接失败，直接说明错误。可以退回普通文字询问，但
不得输出看似可点击的 Markdown 假按钮，也不得假装已经收到用户操作。

## 安全要求

- A2UI 只负责展示与采集意图，不替代业务权限、认证、审计和后端参数校验。
- 不在 UI 中暴露 Token、密码、内部接口地址、请求头或数据库连接信息。
- 高风险或不可逆操作必须提供清晰的目标、影响和确认按钮。
- 用户未确认、交互超时或工具失败时，不执行被确认操作。
- Action `context` 只传递完成业务所需的最少字段。

## 完成标准

一次合格的 A2UI 调用应满足：

- 调用时机符合 Markdown 与 A2UI 的分工；
- UI 明确表达建议、选择或待确认操作；
- 参数符合 v0.9.1 和 Basic Catalog 约束；
- Button 和 Action 结构合法；
- 等待策略与业务流程一致；
- 严格按工具返回结果继续；
- 新交互不会覆盖旧交互历史。
