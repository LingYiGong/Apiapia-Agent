export type ModelTier = "free" | "normal" | "smart";

export interface TieredModel {
  id: string;
}

const FREE_IDS: ReadonlySet<string> = new Set([
  "nvidia/nemotron-3-ultra-550b-a55b:free",
  "nvidia/nemotron-3.5-super-vl:free",
  "openrouter/free",
]);

const NORMAL_IDS: ReadonlySet<string> = new Set([
  "anthropic/claude-sonnet-5.5",
  "openai/gpt-6.1-sol",
  "google/gemini-3.8-flash",
  "deepseek/deepseek-v4.1-flash-1017",
  "qwen/qwen3.8-max-0902",
  "openai/gpt-6-luna",
]);

const SMART_IDS: ReadonlySet<string> = new Set([
  "anthropic/claude-opus-5.5",
  "openai/gpt-6-astra-pro",
  "google/gemini-4-argon",
  "moonshotai/kimi-k3.1-pro",
  "anthropic/claude-fable-5.1",
]);

export function getModelTier(model: TieredModel): ModelTier | null {
  const id = model.id.trim().toLowerCase();
  if (FREE_IDS.has(id)) return "free";
  if (SMART_IDS.has(id)) return "smart";
  if (NORMAL_IDS.has(id)) return "normal";
  return null;
}
