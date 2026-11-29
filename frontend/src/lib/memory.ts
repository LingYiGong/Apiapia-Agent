/** 记忆条目的形状归一化，统一记忆库与对话侧栏的字段与时间口径。 */

/** 归一化后的记忆条目。字段非空，渲染层无需再写兜底。 */
export interface NormalizedMemory {
  /** 稳定 key。优先后端 id，退回 hash，再退回兜底串。 */
  id: string;
  /** 记忆正文。 */
  text: string;
  /** 排序与分组统一按「最近一次变化时间」，编辑过的新记忆自然浮到前面。 */
  effectiveAt: string;
  /** 是否被编辑过（编辑时间晚于创建时间）。 */
  isEdited: boolean;
  /** 归一化后的原始条目，供仍需访问 metadata / score 的场景使用。 */
  raw: Record<string, unknown>;
}

function pickString(...candidates: unknown[]): string {
  for (const c of candidates) {
    if (typeof c === "string" && c.trim()) return c;
  }
  return "";
}

function pickTime(...candidates: unknown[]): string {
  for (const c of candidates) {
    if (typeof c === "string" && c) return c;
    if (typeof c === "number" && Number.isFinite(c)) return new Date(c).toISOString();
  }
  return "";
}

/** 归一化单条不可信后端记忆条目；无 id 时退回 `fallbackId`。 */
export function normalizeMemory(
  raw: unknown,
  fallbackId = "memory",
): NormalizedMemory {
  const r = (raw && typeof raw === "object" ? raw : {}) as Record<string, any>;
  const meta = (r.metadata ?? {}) as Record<string, any>;

  const createdAt = pickTime(r.created_at, meta.created_at, meta.timestamp);
  const updatedAt = pickTime(r.updated_at, meta.updated_at);

  // 正文：memory 是主字段，data / text 是历史别名；实在没有就退回整体序列化，
  // 至少让用户看到内容而不是一张空白卡片。
  let text = pickString(r.memory, r.data, r.text);
  if (!text) {
    try {
      text = JSON.stringify(raw);
    } catch {
      text = "";
    }
  }

  const hasTime =
    !!createdAt && !!updatedAt && new Date(updatedAt).getTime() > new Date(createdAt).getTime();

  return {
    id: pickString(r.id, r.hash) || fallbackId,
    text,
    effectiveAt: updatedAt || createdAt,
    isEdited: hasTime,
    raw: r,
  };
}

/** 批量归一化，可选地按「最近变化时间」倒序。入参同理为 `readonly unknown[]`。 */
export function normalizeMemories(
  list: readonly unknown[] | null | undefined,
  { sort = false }: { sort?: boolean } = {},
): NormalizedMemory[] {
  const out = (list ?? []).map((item, i) => normalizeMemory(item, `mem-${i}`));
  if (sort) {
    out.sort(
      (a, b) => new Date(b.effectiveAt || 0).getTime() - new Date(a.effectiveAt || 0).getTime(),
    );
  }
  return out;
}
