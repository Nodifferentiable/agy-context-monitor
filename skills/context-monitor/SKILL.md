---
name: context-monitor
description: 打开或查询精确上下文窗口占用、缓存命中率、历史累计 Token 消耗与每步平均 tok/s 速度面板。当用户提到打开上下文监控、查看 Token 占用/缓存率/生成速度时使用。
---

# Context Monitor Skill

当用户希望查看当前会话的上下文占用、缓存命中率、历史累计 Token 消耗或每步平均生成速度（tok/s），或要求打开上下文监控面板时：

1. 直接调用 `context-monitor_monitor` MCP 服务器提供的 `open_context_monitor` 工具（可通过 `call_mcp_tool` 调用 `ServerName: "context-monitor_monitor"`, `ToolName: "open_context_monitor"`）。
2. 如果当前会话 ID 已知，可以传入 `{"conversationId": "<current-conversation-id>"}`；否则传 `{}` 自动跟踪最新活跃会话。
3. 调用成功后，右侧辅助面板（Aux Pane）会自动打开或刷新 Context Monitor 实时仪表盘。同时根据工具返回文本向用户简洁汇报关键指标。
