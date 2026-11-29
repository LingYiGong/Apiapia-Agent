import type { AttachmentItem, GeneratedImage, GeneratedVideo, Message, ToolInvocation } from "@/types";
import { getMediaImageUrl } from "@/lib/api";

/** 消息形状归一化：将 DB 中 JSON 字符串形式的媒体/工具字段解析为前端结构。 */

/** 宽松解析：接受对象或 JSON 字符串；解析失败返回 null（不抛）。 */
function parseJsonColumn(raw: unknown): unknown {
  if (raw == null) return null;
  if (typeof raw !== "string") return raw;
  try {
    return JSON.parse(raw);
  } catch {
    return null;
  }
}

function toToolInvocations(raw: unknown): ToolInvocation[] | undefined {
  const parsed = parseJsonColumn(raw);
  if (Array.isArray(parsed) && parsed.length > 0) return parsed as ToolInvocation[];
  return undefined;
}

function toGeneratedImages(raw: unknown): GeneratedImage[] | undefined {
  const parsed = parseJsonColumn(raw);
  if (Array.isArray(parsed) && parsed.length > 0) return parsed as GeneratedImage[];
  return undefined;
}

function toGeneratedVideos(raw: unknown): GeneratedVideo[] | undefined {
  const parsed = parseJsonColumn(raw);
  if (Array.isArray(parsed) && parsed.length > 0) return parsed as GeneratedVideo[];
  return undefined;
}

function toStringArray(raw: unknown): string[] | undefined {
  const parsed = parseJsonColumn(raw);
  if (!Array.isArray(parsed)) return undefined;
  const items = parsed
    .filter((item): item is string => typeof item === "string" && item.trim().length > 0)
    .map((item) => item.trim());
  return items.length > 0 ? items : undefined;
}

function toAttachments(raw: unknown): AttachmentItem[] | undefined {
  const parsed = parseJsonColumn(raw);
  if (Array.isArray(parsed) && parsed.length > 0) {
    return parsed.map((item: any, idx: number): AttachmentItem => {
      const isImg = item.type === "image" || (item.mime_type && item.mime_type.startsWith("image/"));
      let dataUrl = item.data_url || "";
      if (!dataUrl && item.id) {
        dataUrl = getMediaImageUrl(item.id);
      }
      return {
        id: item.id || `att-${idx}-${Date.now()}`,
        name: item.name || (isImg ? "image.png" : "file"),
        size: item.size || item.bytes || (item.text ? item.text.length : 0),
        type: isImg ? "image" : "document",
        mime_type: item.mime_type || (isImg ? "image/jpeg" : "application/octet-stream"),
        data_url: dataUrl,
        text: item.text,
      };
    });
  }
  return undefined;
}

/** 解析后端消息的原始 JSON 列（解析失败只警告不抛，避免单条坏消息阻塞整段会话）。 */
export function hydrateMessage(msg: Message): Message {
  if (
    !msg.generated_images &&
    !msg.generated_videos &&
    !msg.tool_invocations &&
    !msg.user_attachments &&
    !msg.memory_updated
  ) {
    return msg;
  }

  const next: Message = { ...msg };

  if ((!next.attachments || next.attachments.length === 0) && msg.user_attachments) {
    const atts = toAttachments(msg.user_attachments);
    if (atts) next.attachments = atts;
  }

  if (!next.generatedImages && msg.generated_images) {
    const images = toGeneratedImages(msg.generated_images);
    if (images) next.generatedImages = images;
  }
  if (!next.generatedVideos && msg.generated_videos) {
    const videos = toGeneratedVideos(msg.generated_videos);
    if (videos) next.generatedVideos = videos;
  }
  if (!next.toolInvocations && msg.tool_invocations) {
    const tools = toToolInvocations(msg.tool_invocations);
    if (tools) next.toolInvocations = tools;
  }
  if (msg.memory_updated != null) {
    next.memory_updated = toStringArray(msg.memory_updated);
  }

  return next;
}

export function hydrateMessages(list: Message[] | null | undefined): Message[] {
  return (list ?? []).map(hydrateMessage);
}
