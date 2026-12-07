import type { Translator } from "@/i18n";
import type { ToolInvocation } from "@/types";

export function isBrowserTool(toolName: string): boolean {
  return toolName.startsWith("browser_");
}

export function getToolLabel(toolName: string, t: Translator): string {
  switch (toolName) {
    case "search":
    case "web_search":
      return t("chat.message.toolSearch");
    case "image_generation":
      return t("chat.message.toolImage");
    case "video_generation":
      return t("chat.message.toolVideo");
    case "browser_open":
      return t("chat.message.toolBrowserOpen");
    case "browser_click":
      return t("chat.message.toolBrowserClick");
    case "browser_type":
      return t("chat.message.toolBrowserType");
    case "browser_scroll":
      return t("chat.message.toolBrowserScroll");
    case "browser_snapshot":
      return t("chat.message.toolBrowserSnapshot");
    case "browser_back":
      return t("chat.message.toolBrowserBack");
    case "browser_screenshot":
      return t("chat.message.toolBrowserScreenshot");
    case "create_scheduled_task":
      return t("chat.message.toolTaskCreate");
    case "list_scheduled_tasks":
      return t("chat.message.toolTaskList");
    case "toggle_scheduled_task":
      return t("chat.message.toolTaskToggle");
    case "delete_scheduled_task":
      return t("chat.message.toolTaskDelete");
    default:
      return t("chat.message.toolOther", { name: toolName });
  }
}

export function getToolArgsSummary(tool: ToolInvocation): string {
  const args = tool.args;
  if (!args || typeof args !== "object") return "";
  if (typeof args.url === "string" && args.url.trim()) {
    return args.url.replace(/^https?:\/\//i, "").slice(0, 64);
  }
  if (typeof args.query === "string" && args.query.trim()) {
    return args.query.slice(0, 50);
  }
  if (typeof args.text === "string" && args.text.trim()) {
    return `“${args.text.slice(0, 40)}”`;
  }
  if (args.element_id != null) {
    return `#${args.element_id}`;
  }
  if (typeof args.direction === "string") {
    return args.direction;
  }
  if (typeof args.prompt === "string" && args.prompt.trim()) {
    return args.prompt.slice(0, 50);
  }
  return "";
}
