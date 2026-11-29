import type { MessageKey, Translator } from "@/i18n";

export type TimeBucketKey = "last24h" | "last3d" | "last7d" | "earlier";
export type GroupKey = "pinned" | TimeBucketKey;

export const BUCKET_TITLE_KEYS: Record<TimeBucketKey, MessageKey> = {
  last24h: "common.timeGroups.last24h",
  last3d: "common.timeGroups.last3d",
  last7d: "common.timeGroups.last7d",
  earlier: "common.timeGroups.earlier",
};

export interface TimeSection<T> {
  key: GroupKey;
  title: string;
  items: T[];
}

const HOUR_MS = 60 * 60 * 1000;
const DAY_MS = 24 * HOUR_MS;

export const TIME_BUCKET_SPANS: { key: TimeBucketKey; spanMs: number }[] = [
  { key: "last24h", spanMs: 1 * DAY_MS },
  { key: "last3d", spanMs: 3 * DAY_MS },
  { key: "last7d", spanMs: 7 * DAY_MS },
];

export interface GroupOptions<T> {
  t: Translator;
  getTime: (item: T) => number;
  isPinned?: (item: T) => boolean;
  getPinOrder?: (item: T) => number;
  pinnedTitleKey?: MessageKey;
}

export function bucketOf(timestampMs: number, now: number = Date.now()): TimeBucketKey {
  for (const { key, spanMs } of TIME_BUCKET_SPANS) {
    if (timestampMs >= now - spanMs) return key;
  }
  return "earlier";
}

export function groupByTimeBuckets<T>(
  items: readonly T[],
  {
    t,
    getTime,
    isPinned,
    getPinOrder,
    pinnedTitleKey = "common.timeGroups.pinnedConversations",
  }: GroupOptions<T>
): TimeSection<T>[] {
  const pinned: T[] = [];
  const buckets: Record<TimeBucketKey, T[]> = {
    last24h: [],
    last3d: [],
    last7d: [],
    earlier: [],
  };

  const now = Date.now();

  for (const item of items) {
    if (isPinned?.(item)) {
      pinned.push(item);
      continue;
    }
    buckets[bucketOf(getTime(item), now)].push(item);
  }

  const byTimeDesc = (a: T, b: T) => getTime(b) - getTime(a);
  for (const { key } of TIME_BUCKET_SPANS) buckets[key].sort(byTimeDesc);
  buckets.earlier.sort(byTimeDesc);

  if (getPinOrder) {
    pinned.sort((a, b) => getPinOrder(a) - getPinOrder(b));
  } else {
    pinned.sort(byTimeDesc);
  }

  const sections: TimeSection<T>[] = [];

  if (pinned.length > 0) {
    sections.push({
      key: "pinned",
      title: t(pinnedTitleKey),
      items: pinned,
    });
  }

  for (const key of ["last24h", "last3d", "last7d", "earlier"] as const) {
    if (buckets[key].length > 0) {
      sections.push({
        key,
        title: t(BUCKET_TITLE_KEYS[key]),
        items: buckets[key],
      });
    }
  }

  return sections;
}
