/** 模型选择器精选推荐档位（按原始 id 精确匹配，其余模型归入「自定义」）。 */
export type ModelTier = "free" | "normal" | "smart";

export interface TieredModel {
  id: string;
}

/** 「免费」档：只展示置顶的三个免费入口，顺序由 lib/models.ts 的置顶分数决定。 */
const FREE_IDS: ReadonlySet<string> = new Set([
  "nvidia/nemotron-3-ultra-550b-a55b:free",
  "nvidia/nemotron-3.5-super-vl:free",
  "openrouter/free",
]);

/**
 * 「正常」档：精选的日常性价比模型。
 *
 * 覆盖写作、编程、长上下文、视觉和低价高频几个方向；同厂商只保留定位不同的代表，
 * 避免同价位、同能力的重复条目。
 */
const NORMAL_IDS: ReadonlySet<string> = new Set([
  "anthropic/claude-sonnet-5.5",
  "openai/gpt-6.1-sol",
  "google/gemini-3.8-flash",
  "deepseek/deepseek-v4.1-flash-1017",
  "qwen/qwen3.8-max-0902",
  "openai/gpt-6-luna",
]);

/**
 * 「聪明」档：精选的旗舰模型。
 *
 * 只保留当前第一梯队各大生态的代表；同系列的普通版、旧快照和 `:batch` 变体不重复列出。
 */
const SMART_IDS: ReadonlySet<string> = new Set([
  "anthropic/claude-opus-5.5",
  "openai/gpt-6-astra-pro",
  "google/gemini-4-argon",
  "moonshotai/kimi-k3.1-pro",
  "anthropic/claude-fable-5.1",
]);

/** 当前 id 属于哪个推荐档；不在任何精选清单里时返回 null（只在自定义里出现）。 */
export function getModelTier(model: TieredModel): ModelTier | null {
  const id = model.id.trim().toLowerCase();
  if (FREE_IDS.has(id)) return "free";
  if (SMART_IDS.has(id)) return "smart";
  if (NORMAL_IDS.has(id)) return "normal";
  return null;
}
