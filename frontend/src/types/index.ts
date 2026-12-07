export interface User {
  id: string;
  username: string;
  email: string;
  is_superuser?: boolean;
  is_active?: boolean;
  can_access_all_models?: boolean;
  created_at: string;
  updated_at: string;
}

export interface Conversation {
  id: string;
  user_id: string;
  username?: string;
  title: string;
  model: string;
  is_deleted?: boolean;
  deleted_at?: string;
  is_pinned?: boolean;
  pin_order?: number;
  created_at: string;
  updated_at: string;
  last_message_at?: string;
}

export interface AttachmentItem {
  id: string;
  name: string;
  size: number;
  type: "image" | "document";
  mime_type: string;
  data_url: string;
  text?: string;
}

export interface SearchResultItem {
  title: string;
  url: string;
  snippet: string;
  hostname?: string;
  icon?: string;
}

export interface ToolInvocation {
  toolCallId: string;
  toolName: string;
  args: any;
  state: "call" | "result";
  result?: any;
}

export interface GeneratedImage {
  id?: string;
  // Only populated for the very first render of a freshly streamed image; the
  // durable reference is `id`, resolved through /api/media/images/{id}.
  url?: string;
  prompt: string;
  provider: string;
  model: string;
  ext?: string;
  bytes?: number;
}

export interface GeneratedVideo {
  id?: string;
  url?: string;
  prompt: string;
  provider: string;
  model: string;
  ext?: string;
  bytes?: number;
}

export interface Message {
  id?: string;
  parent_id?: string | null;
  conversation_id?: string;
  role: "system" | "user" | "assistant" | "tool";
  content: string;
  attachments?: AttachmentItem[];
  search_results?: SearchResultItem[] | string;
  generated_images?: string | null;
  generated_videos?: string | null;
  user_attachments?: string | null;
  tool_invocations?: ToolInvocation[] | string | null;
  search_query?: string | null;
  /** 'stop' = complete, 'abort' = user stopped, 'error' = failed, 'length' = token truncated, 'content_filter' = blocked */
  finish_reason?: "stop" | "abort" | "error" | "length" | "content_filter" | (string & {}) | null;
  toolInvocations?: ToolInvocation[];
  generatedImages?: GeneratedImage[];
  generatedVideos?: GeneratedVideo[];
  model?: string;
  token_usage?: number;
  prompt_tokens?: number;
  completion_tokens?: number;
  duration_ms?: number;
  thinking_duration_ms?: number;
  ttft_ms?: number;
  suggested_questions?: string[];
  memory_updated?: string[] | string | null;
  created_at?: string;
}

export interface MemoryItem {
  id: string;
  memory: string;
  user_id?: string;
  created_at?: string;
  updated_at?: string;
  metadata?: Record<string, any>;
  score?: number;
}

export interface ConsolidationPlanItem {
  id?: string;
  text: string;
  old_text?: string;
  category?: string;
  importance?: number;
  reason?: string;
}

export interface ConsolidationPlan {
  to_delete: ConsolidationPlanItem[];
  to_update: ConsolidationPlanItem[];
  to_add: ConsolidationPlanItem[];
  to_keep: ConsolidationPlanItem[];
}

export interface ConsolidationPreviewResponse {
  status: string;
  message?: string;
  total_count?: number;
  summary?: string;
  plan?: ConsolidationPlan;
}

export interface ConsolidationSnapshotStatus {
  has_snapshot: boolean;
  snapshot_time?: string | null;
  count: number;
}


export interface UserSetting {
  id: string;
  user_id: string;
  default_model: string;
  memory_model?: string;
  consolidation_model?: string;
  image_model?: string | null;
  video_model?: string | null;
  /** 语音识别与语音合成分开两个字段：上游是两族互不相交的模型 */
  stt_model?: string | null;
  tts_model?: string | null;
  system_prompt: string;
  custom_instructions_about_user?: string;
  custom_instructions_response_style?: string;
  temperature: number;
  memory_enabled: boolean;
  web_search_mode?: "auto" | "on" | "off";
}

export interface ImageModelItem {
  id: string;
  name: string;
  provider: string;
  description?: string;
  is_free: boolean;
}

export interface ImageModelsResponse {
  total: number;
  models: ImageModelItem[];
  can_access_all_models: boolean;
  synced: boolean;
}

export interface VideoModelItem {
  id: string;
  name: string;
  provider: string;
  description?: string;
  is_free: boolean;
}

export interface VideoModelsResponse {
  total: number;
  models: VideoModelItem[];
  can_access_all_models: boolean;
  synced: boolean;
}

/** 语音模型目录项 */
export interface AudioModelItem {
  id: string;
  name: string;
  provider: string;
  description?: string;
  is_free: boolean;
  capability: "stt" | "tts";
  /** 该合成模型支持的音色；识别模型为 null */
  supported_voices?: string[] | null;
}

export interface AudioModelsResponse {
  total: number;
  models: AudioModelItem[];
  can_access_all_models: boolean;
  synced: boolean;
}

/** Provider pricing is per token in USD; keep the raw values from the catalog. */
export interface ModelPricing {
  prompt?: string | number;
  completion?: string | number;
  request?: string | number;
  image?: string | number;
}

export interface ModelCatalogItem {
  id: string;
  name: string;
  provider: string;
  description: string;
  is_free?: boolean;
  is_multimodal?: boolean;
  is_default?: boolean;
  pricing?: ModelPricing;
}

export interface ModelUsageItem {
  model: string;
  calls: number;
  prompt_tokens: number;
  completion_tokens: number;
  total_tokens: number;
  cost_usd: number;
  cost_cny: number;
  is_free: boolean;
}

export interface DailyUsageItem {
  date: string;
  calls: number;
  tokens: number;
  cost_usd: number;
  cost_cny: number;
}

export interface MyUsageStats {
  period?: string;
  user_id: string;
  username: string;
  is_superuser: boolean;
  total_conversations: number;
  total_messages: number;
  total_tokens: number;
  prompt_tokens: number;
  completion_tokens: number;
  estimated_cost_usd: number;
  estimated_cost_cny: number;
  model_breakdown: ModelUsageItem[];
  daily_trend: DailyUsageItem[];
}

export interface AdminUserUsageItem {
  user_id: string;
  username: string;
  email: string;
  is_superuser: boolean;
  is_active: boolean;
  can_access_all_models?: boolean;
  created_at: string;
  conversations_count: number;
  messages_count: number;
  total_tokens: number;
  prompt_tokens: number;
  completion_tokens: number;
  estimated_cost_usd: number;
  estimated_cost_cny: number;
  top_model: string;
}

export interface AdminOverviewStats {
  period?: string;
  total_users: number;
  active_users: number;
  total_conversations: number;
  total_messages: number;
  total_tokens: number;
  total_prompt_tokens: number;
  total_completion_tokens: number;
  total_cost_usd: number;
  total_cost_cny: number;
  users: AdminUserUsageItem[];
  model_breakdown: ModelUsageItem[];
  daily_trend: DailyUsageItem[];
}

export type TaskScheduleType = "interval" | "daily" | "weekly" | "once";
export type TaskNotifyChannel = "in_app" | "email" | "webhook" | "telegram" | "bark";

export interface NotifyTargetConfig {
  email?: string;
  webhook_url?: string;
  telegram_bot_token?: string;
  telegram_chat_id?: string;
  bark_url?: string;
}

export interface ScheduledTaskItem {
  id: string;
  name: string;
  prompt: string;
  schedule_type: TaskScheduleType | string;
  interval_minutes?: number | null;
  schedule_time?: string | null;
  schedule_weekdays: number[];
  timezone: string;
  model?: string | null;
  web_search_enabled: boolean;
  browser_enabled: boolean;
  notify_channels: string[];
  notify_target: NotifyTargetConfig;
  notify_on_change_only: boolean;
  enabled: boolean;
  status: "idle" | "running" | "paused" | "completed" | "error" | string;
  next_run_at?: string | null;
  last_run_at?: string | null;
  last_run_status?: string | null;
  last_result_preview?: string | null;
  run_count: number;
  conversation_id?: string | null;
  created_at: string;
  updated_at: string;
}

export interface TaskRunItem {
  id: string;
  task_id: string;
  trigger: string;
  status: "running" | "success" | "error" | string;
  model?: string | null;
  output_text?: string | null;
  error_message?: string | null;
  tool_invocations: ToolInvocation[];
  search_results: SearchResultItem[];
  generated_images: GeneratedImage[];
  notified_channels: string[];
  notify_errors: Record<string, string>;
  prompt_tokens: number;
  completion_tokens: number;
  total_tokens: number;
  duration_ms: number;
  started_at: string;
  finished_at?: string | null;
}

export interface NotificationItem {
  id: string;
  task_id?: string | null;
  run_id?: string | null;
  title: string;
  body: string;
  level: "info" | "success" | "warning" | "error" | string;
  is_read: boolean;
  created_at: string;
}

export interface NotificationListResponse {
  unread_count: number;
  items: NotificationItem[];
}

export interface BrowserFrameState {
  session_id: string;
  url: string;
  title?: string;
  frame_seq?: number;
  paused_by_user?: boolean;
  in_agent_turn?: boolean;
  viewport_width?: number;
  viewport_height?: number;
  preview_data_url?: string;
}
