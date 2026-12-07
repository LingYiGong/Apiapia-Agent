import { acceptLanguageHeader, getTranslator, resolveStoredLocale } from "@/i18n/runtime";

export function getApiBase(): string {
  // SSR / 构建期：可以直接指向内网地址。
  if (typeof window === "undefined") {
    return process.env.INTERNAL_API_URL || "http://backend:8000/api";
  }

  // 浏览器端 base URL 选择：
  // 1. 配置了 NEXT_PUBLIC_API_URL（如纯静态导出）时直连后端地址
  // 2. 否则走同源代理路由 /api/backend
  const directUrl = process.env.NEXT_PUBLIC_API_URL || "";

  if (directUrl.trim()) {
    return directUrl.trim().replace(/\/+$/, "");
  }

  return "/api/backend";
}

export function getToken(): string | null {
  if (typeof window !== "undefined") {
    return localStorage.getItem("token");
  }
  return null;
}

export function setToken(token: string) {
  if (typeof window !== "undefined") {
    localStorage.setItem("token", token);
  }
}

export function removeToken() {
  if (typeof window !== "undefined") {
    localStorage.removeItem("token");
  }
}

/** JWT travels as a query param for <img src>; backend sets Referrer-Policy: no-referrer. */
export function getMediaImageUrl(imageId: string, download = false): string {
  const base = getApiBase();
  const token = getToken();
  const params = new URLSearchParams();
  if (token) params.set("token", token);
  if (download) params.set("download", "1");
  const qs = params.toString();
  return `${base}/media/images/${imageId}${qs ? `?${qs}` : ""}`;
}

export function getMediaVideoUrl(videoId: string, download = false): string {
  const base = getApiBase();
  const token = getToken();
  const params = new URLSearchParams();
  if (token) params.set("token", token);
  if (download) params.set("download", "1");
  const qs = params.toString();
  return `${base}/media/videos/${videoId}${qs ? `?${qs}` : ""}`;
}

export function getBrowserFrameUrl(
  sessionId: string,
  fresh = true,
  cacheBust?: number
): string {
  const base = getApiBase();
  const token = getToken();
  const params = new URLSearchParams();
  if (token) params.set("token", token);
  params.set("fresh", fresh ? "1" : "0");
  if (cacheBust != null) params.set("t", String(cacheBust));
  return `${base}/browser/sessions/${sessionId}/frame?${params.toString()}`;
}

/** Error carrying the HTTP status (network failures reject with TypeError instead). */
export class ApiError extends Error {
  status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

function handleUnauthorized() {
  removeToken();
  if (typeof window !== "undefined" && !window.location.pathname.startsWith("/login")) {
    window.location.href = "/login";
  }
}

function localeHeaders(headers: Headers): void {
  headers.set("Accept-Language", acceptLanguageHeader());
}

export async function apiRequest<T = any>(
  path: string,
  options: RequestInit = {}
): Promise<T> {
  const token = getToken();
  const headers = new Headers(options.headers || {});

  if (!headers.has("Content-Type") && !(options.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  localeHeaders(headers);

  const base = getApiBase();
  const url = `${base}${path.startsWith("/") ? path : `/${path}`}`;
  const response = await fetch(url, {
    ...options,
    headers,
  });

  if (response.status === 401) {
    handleUnauthorized();
    throw new ApiError("Unauthorized", 401);
  }

  if (!response.ok) {
    let errorMsg = `API request failed with status ${response.status}`;
    try {
      const err = await response.json();
      if (err.code) {
        console.warn(`[api] ${response.status} ${err.code}: ${errorMsg}`);
      }
      errorMsg = err.detail || err.message || errorMsg;
    } catch (_) {}
    throw new ApiError(errorMsg, response.status);
  }

  if (response.status === 204) {
    return null as T;
  }

  return response.json();
}

import { AttachmentItem, SearchResultItem, ToolInvocation, GeneratedImage, GeneratedVideo } from "../types";

/**
 * Handle Server-Sent Events (SSE) streaming for chat
 */
export async function streamChatResponse(
  payload: {
    conversation_id?: string;
    message: string;
    model?: string;
    provider?: string;
    temperature?: number;
    max_tokens?: number;
    reasoning_effort?: string;
    system_prompt_override?: string;
    quoted_message_id?: string;
    parent_message_id?: string;
    regenerate_message_id?: string;
    quoted_content?: string;
    memory_enabled?: boolean;
    memory_score_threshold?: number;
    web_search_mode?: "auto" | "on" | "off";
    image_gen_mode?: boolean;
    video_gen_mode?: boolean;
    single_turn_mode?: boolean;
    suggest_followups?: boolean;
    attachments?: AttachmentItem[];
  },
  callbacks: {
    onMeta?: (meta: {
      conversation_id: string;
      user_message_id?: string;
      model: string;
      retrieved_memories: any[];
      search_query?: string | null;
      context_truncated?: boolean;
      dropped_messages_count?: number;
    }) => void;
    onTitle?: (data: { title: string; conversation_id: string }) => void;
    onMemoryUpdated?: (data: { conversation_id?: string; facts: string[] }) => void;
    onSuggestions?: (data: { suggestions: string[]; conversation_id: string }) => void;
    onSearchStart?: (data: { query: string }) => void;
    onSearchResults?: (data: { query: string; results: SearchResultItem[] }) => void;
    onToolCall?: (data: { toolCallId: string; toolName: string; args: any }) => void;
    onToolResult?: (data: { toolCallId: string; result: any }) => void;
    onImageResult?: (data: { toolCallId: string; imageId?: string | null; url: string; prompt: string; provider: string; model: string }) => void;
    onVideoResult?: (data: { toolCallId: string; videoId?: string | null; prompt: string; provider: string; model: string }) => void;
    onBrowserFrame?: (data: {
      session_id: string;
      url: string;
      title?: string;
      frame_seq?: number;
      paused_by_user?: boolean;
      in_agent_turn?: boolean;
      viewport_width?: number;
      viewport_height?: number;
      preview_data_url?: string;
    }) => void;
    onToken?: (token: string) => void;
    onError?: (error: string, info?: { finishReason?: "stop" | "abort" | "error" | "length" | "content_filter" | (string & {}) }) => void;
    onDone?: (doneMeta: {
      conversation_id: string;
      /** Server-assigned id of the persisted assistant row; powers regenerate/delete. */
      message_id?: string | null;
      persisted?: boolean;
      persist_error?: string;
      /** Sanitized final reply content; prefer this over raw streaming tokens. */
      content?: string;
      model?: string;
      duration_ms?: number;
      thinking_duration_ms?: number;
      ttft_ms?: number;
      suggested_questions?: string[];
      prompt_tokens?: number;
      completion_tokens?: number;
      total_tokens?: number;
      created_at?: string;
      search_results?: SearchResultItem[];
      search_query?: string | null;
      finish_reason?: "stop" | "abort" | "error" | "length" | "content_filter" | (string & {});
      tool_invocations?: ToolInvocation[];
      generated_images?: GeneratedImage[];
      generated_videos?: GeneratedVideo[];
    }) => void;

  },
  opts?: {
    signal?: AbortSignal;
  }
) {
  const token = getToken();
  const base = getApiBase();
  const url = `${base}/chat`;

  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    "Accept-Language": acceptLanguageHeader(),
  };
  // 无 token 时不要发空的 Authorization 头 —— 空字符串会被 /api/backend 代理
  // 原样转发给后端，某些网关会把 "" 当成一个格式非法的凭据而直接 400。
  if (token) headers.Authorization = `Bearer ${token}`;

  const response = await fetch(url, {
    method: "POST",
    headers,
    body: JSON.stringify(payload),
    signal: opts?.signal,
  });

  if (response.status === 401) {
    handleUnauthorized();
    throw new ApiError("Unauthorized", 401);
  }

  if (!response.ok) {
    let errorText = `Error: ${response.status} ${response.statusText}`;
    try {
      const raw = await response.text();
      if (raw) {
        // 后端错误体通常是 {"detail": "..."}，但也有纯文本。
        try {
          const parsed = JSON.parse(raw);
          errorText = parsed?.detail || parsed?.message || raw;
        } catch (_) {
          errorText = raw;
        }
      }
    } catch (_) {}
    throw new ApiError(errorText, response.status);
  }

  const reader = response.body?.getReader();
  if (!reader) {
    throw new Error(getTranslator(resolveStoredLocale())("chat.message.streamUnsupported"));
  }

  const decoder = new TextDecoder();
  let buffer = "";
  let eventName = "";
  let eventData: string[] = [];
  let sawDone = false;
  let sawError = false;

  // Parse the WHATWG/HTML SSE wire format instead of assuming one JSON event
  // per network chunk. Events may be split across chunks and data may span
  // multiple lines. See MDN's SSE event stream format.
  let streamInThinking = false;
  const dispatchEvent = () => {
    if (eventData.length === 0) {
      eventName = "";
      return;
    }
    const dataStr = eventData.join("\n");
    eventData = [];
    const type = eventName || "message";
    eventName = "";
    try {
      const parsed = JSON.parse(dataStr);
      if (parsed.type === "meta") {
        callbacks.onMeta?.(parsed);
      } else if (parsed.type === "title") {
        callbacks.onTitle?.(parsed);
      } else if (parsed.type === "memory_updated") {
        callbacks.onMemoryUpdated?.(parsed);
      } else if (parsed.type === "suggestions") {
        callbacks.onSuggestions?.(parsed);
      } else if (parsed.type === "search_start") {
        callbacks.onSearchStart?.(parsed);
      } else if (parsed.type === "search_results") {
        callbacks.onSearchResults?.(parsed);
      } else if (parsed.type === "tool_call") {
        callbacks.onToolCall?.(parsed);
      } else if (parsed.type === "tool_result") {
        callbacks.onToolResult?.(parsed);
      } else if (parsed.type === "image_result") {
        callbacks.onImageResult?.(parsed);
      } else if (parsed.type === "video_result") {
        callbacks.onVideoResult?.(parsed);
      } else if (parsed.type === "browser_frame") {
        callbacks.onBrowserFrame?.(parsed);
      } else if (parsed.type === "reasoning") {
        if (typeof parsed.delta === "string") {
          if (!streamInThinking) {
            streamInThinking = true;
            callbacks.onToken?.("<think>\n");
          }
          callbacks.onToken?.(parsed.delta);
        }
      } else if (parsed.type === "content") {
        if (streamInThinking) {
          streamInThinking = false;
          callbacks.onToken?.("\n</think>\n\n");
        }
        if (typeof parsed.delta === "string") callbacks.onToken?.(parsed.delta);
      } else if (parsed.type === "done") {
        if (streamInThinking) {
          streamInThinking = false;
          callbacks.onToken?.("\n</think>\n\n");
        }
        sawDone = true;
        callbacks.onDone?.(parsed);
      } else if (parsed.type === "error") {
        if (streamInThinking) {
          streamInThinking = false;
          callbacks.onToken?.("\n</think>\n\n");
        }
        sawError = true;
        callbacks.onError?.(parsed.error || getTranslator(resolveStoredLocale())("chat.message.modelStreamFailed"), {
          finishReason: parsed.finish_reason,
        });
      }
    } catch (e) {
      console.error(`Failed to parse SSE ${type} JSON:`, dataStr, e);
    }
  };


  const consumeText = (text: string, flush = false) => {
    buffer += text.replace(/\r\n/g, "\n").replace(/\r/g, "\n");
    const lines = buffer.split("\n");
    buffer = lines.pop() || "";
    for (const line of lines) {
      if (line === "") {
        dispatchEvent();
        continue;
      }
      if (line.startsWith(":")) continue; // SSE keep-alive comment
      const colon = line.indexOf(":");
      const field = colon === -1 ? line : line.slice(0, colon);
      let value = colon === -1 ? "" : line.slice(colon + 1);
      if (value.startsWith(" ")) value = value.slice(1);
      if (field === "event") eventName = value;
      else if (field === "data") eventData.push(value);
      // id/retry are valid SSE fields but are not needed for this POST stream.
    }
    if (flush) {
      if (buffer) {
        const line = buffer;
        buffer = "";
        if (!line.startsWith(":")) {
          const colon = line.indexOf(":");
          const field = colon === -1 ? line : line.slice(0, colon);
          let value = colon === -1 ? "" : line.slice(colon + 1);
          if (value.startsWith(" ")) value = value.slice(1);
          if (field === "event") eventName = value;
          else if (field === "data") eventData.push(value);
        }
      }
      dispatchEvent();
    }
  };

  const onAbort = () => {
    try {
      void reader.cancel();
    } catch (_) {}
  };
  if (opts?.signal) {
    if (opts.signal.aborted) {
      onAbort();
      return;
    }
    opts.signal.addEventListener("abort", onAbort, { once: true });
  }

  try {
    while (true) {
      if (opts?.signal?.aborted) break;
      const { done, value } = await reader.read();
      if (done) {
        if (!opts?.signal?.aborted) {
          consumeText(decoder.decode(), true);
        }
        break;
      }
      if (opts?.signal?.aborted) break;
      consumeText(decoder.decode(value, { stream: true }));
    }
    if (!sawDone && !sawError && !opts?.signal?.aborted) {
      callbacks.onError?.(getTranslator(resolveStoredLocale())("chat.message.streamInterrupted"));
    }
  } catch (e: any) {
    // Intentional stop via AbortController: exit silently without onError
    if (e?.name === "AbortError" || opts?.signal?.aborted) {
      try {
        void reader.cancel();
      } catch (_) {}
      return;
    }
    // If 'done' was already received, the main assistant reply is complete;
    // any network reset during trailing title/suggestions/memory events must not
    // abort finalization or discard the completed reply.
    if (sawDone) {
      console.warn("SSE stream closed after 'done' event while awaiting trailing metadata:", e);
      return;
    }
    throw e;
  } finally {
  if (opts?.signal) {
      opts.signal.removeEventListener("abort", onAbort);
    }
  }
}

export async function exportConversationFile(
  conversationId: string,
  format: "markdown" | "json",
  fallbackTitle = "conversation"
): Promise<void> {
  const token = getToken();
  const base = getApiBase();
  const url = `${base}/conversations/${conversationId}/export?format=${format}`;
  const headers: Record<string, string> = {
    "Accept-Language": acceptLanguageHeader(),
  };
  if (token) headers.Authorization = `Bearer ${token}`;

  const response = await fetch(url, { headers });
  if (response.status === 401) {
    handleUnauthorized();
    throw new ApiError("Unauthorized", 401);
  }
  if (!response.ok) {
    throw new ApiError(`Export failed with status ${response.status}`, response.status);
  }

  const blob = await response.blob();
  const ext = format === "json" ? "json" : "md";
  const safeName =
    fallbackTitle.replace(/[\\/:*?"<>|\r\n]+/g, "").trim() || "conversation";
  const blobUrl = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = blobUrl;
  a.download = `${safeName}.${ext}`;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(blobUrl);
}
