import type {
  AudioModelItem,
  ImageModelItem,
  VideoModelItem,
  ModelCatalogItem,
  ModelPricing,
} from "@/types";
import { getModelGuide, normalizeModelId, type ModelGuide } from "@/lib/modelGuide";

/** 模型目录的纯逻辑层。 */

/** 两个 API 返回体共同满足的最小结构。 */
export interface ModelLike {
  id: string;
  name: string;
  provider?: string;
  description?: string;
  is_free?: boolean;
  is_multimodal?: boolean;
  is_default?: boolean;
  pricing?: ModelPricing;
}

/** 归一化后的模型选项。 */
export interface ModelOption {
  id: string;
  name: string;
  provider: string;
  description?: string;
  isFree: boolean;
  isMultimodal: boolean;
  isDefault?: boolean;
  /** 厂商返回的原始价格（USD / token）；目录没有价格时为 undefined */
  pricing?: ModelPricing;
  /** 选型画像；未命中画像表时为 undefined */
  guide?: ModelGuide;
  /** 由适配器算好的展示顺序，越小越靠前 */
  rank: number;
}

/**
 * 是否免费模型。
 *
 * 优先采用后端下发的 `is_free`（绘图模型目录里它是必填布尔值，权威）；
 * 语言模型目录里它是可选的，缺失时退回 id / 名称 / provider 启发式。
 */
export function isFreeModel(m: ModelLike): boolean {
  if (m.is_free) return true;
  const id = (m.id || "").toLowerCase();
  const name = (m.name || "").toLowerCase();
  return (
    id === "openrouter/free" ||
    id.includes("openrouter/free") ||
    id.endsWith(":free") ||
    id.includes(":free") ||
    id.includes("/free") ||
    name.includes("(free)") ||
    name.includes("free") ||
    name.includes("免费") ||
    m.provider === "ollama"
  );
}

export function isMultimodalModel(m: ModelLike): boolean {
  if (m.is_multimodal !== undefined) return m.is_multimodal;
  const id = (m.id || "").toLowerCase();
  const name = (m.name || "").toLowerCase();
  const desc = (m.description || "").toLowerCase();

  return (
    id.includes("vision") ||
    id.includes("-vl") ||
    id.includes("_vl") ||
    id.includes("vl-") ||
    id.includes("multimodal") ||
    id.includes("4o") ||
    id.includes("gemini") ||
    id.includes("claude-3") ||
    id.includes("pixtral") ||
    id.includes("llava") ||
    id.includes("minicpm-v") ||
    name.includes("vision") ||
    name.includes("多模态") ||
    desc.includes("多模态") ||
    desc.includes("视觉")
  );
}

/** 尚未分配 rank 的模型选项（排序期间使用） */
export type UnrankedModelOption = Omit<ModelOption, "rank">;

/** 「免费」档置顶顺序（仅匹配 `:free` 与 `openrouter/free`，不影响付费线路排序）。 */
const FEATURED_PIN_ORDER: readonly string[] = [
  "nvidia/nemotron-3-ultra-550b-a55b:free",
  "nvidia/nemotron-3.5-super-vl:free",
  "openrouter/free",
];

/** id → 置顶分数。负数越小越靠前，且整体排在系统默认模型（-1）之前。 */
const FEATURED_PIN_SCORES: ReadonlyMap<string, number> = new Map(
  FEATURED_PIN_ORDER.map((id, index) => [id, -100 + index] as const),
);

/** 模型优先级排序评分：越小越靠前 */
export function getModelPriorityScore(m: UnrankedModelOption, isVocabMode = false): number {
  const id = m.id.toLowerCase();

  if (isVocabMode) {
    if (id === "google/gemini-2.5-flash-lite" || id.includes("gemini-2.5-flash-lite")) return -30;
    if (id === "openai/gpt-4o-mini" || id.includes("gpt-4o-mini")) return -20;
    if (id.includes("gemini") && (id.includes("flash") || id.includes("lite"))) return -15;
    if (id.includes("gemini") || id.startsWith("google/")) return -12;
    if (id.includes("gpt-4o") || id.startsWith("openai/")) return -5;
  }

  if (!isVocabMode) {
    const pinnedScore = FEATURED_PIN_SCORES.get(id);
    if (pinnedScore !== undefined) return pinnedScore;
  }

  if (m.isDefault) return -1;

  if (id === "openrouter/free" || id.includes("openrouter/free")) return 0;

  if (m.guide) {
    switch (m.guide.priceTier) {
      case "premium":
        return 1;
      case "standard":
        return 2;
      case "free":
        return 3;
      default:
        return 4;
    }
  }

  if (m.isFree) return 20;

  return 30;
}

export function toChatModelOptions(models: ModelCatalogItem[], isVocabMode = false): ModelOption[] {
  const decorated = models.map((m) => {
    const isFree = isFreeModel(m);
    const base = getModelGuide(m.id);
    // Override priceTier for `:free` variants of paid models.
    const guide = base && isFree ? { ...base, priceTier: "free" as const } : base;
    return {
      id: m.id,
      name: m.name,
      provider: m.provider,
      description: m.description,
      isFree,
      isMultimodal: isMultimodalModel(m),
      isDefault: Boolean(m.is_default),
      pricing: m.pricing,
      guide,
    };
  });

  return decorated
    .map((o) => ({ o, score: getModelPriorityScore(o, isVocabMode) }))
    .sort((a, b) => {
      if (a.score !== b.score) return a.score - b.score;
      return a.o.name.localeCompare(b.o.name);
    })
    .map((entry, rank) => ({ ...entry.o, rank }));
}

export interface MediaCatalogItem {
  id: string;
  name: string;
  provider: string;
  description?: string;
  is_free: boolean;
}

export function toMediaModelOptions<T extends MediaCatalogItem>(models: readonly T[]): ModelOption[] {
  return models
    .map((m) => ({
      id: m.id,
      name: m.name,
      provider: m.provider,
      description: m.description,
      isFree: m.is_free,
      isMultimodal: false,
      guide: undefined,
    }))
    .sort((a, b) => {
      if (a.isFree !== b.isFree) return a.isFree ? -1 : 1;
      return a.id.localeCompare(b.id);
    })
    .map((o, rank) => ({ ...o, rank }));
}

export const toImageModelOptions = (models: ImageModelItem[]) => toMediaModelOptions(models);
export const toVideoModelOptions = (models: VideoModelItem[]) => toMediaModelOptions(models);
export const toAudioModelOptions = (models: AudioModelItem[]) => toMediaModelOptions(models);

