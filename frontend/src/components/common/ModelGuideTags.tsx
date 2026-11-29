"use client";

import React from "react";
import { cn } from "@/lib/utils";
import { useI18n } from "@/i18n";
import type { MessageKey } from "@/i18n";
import type { PriceTier } from "@/lib/modelGuide";
import type { ModelPricing } from "@/types";

const PRICE_LABEL_KEYS: Record<PriceTier, MessageKey> = {
  free: "settings.modelGuide.price.free",
  budget: "settings.modelGuide.price.budget",
  standard: "settings.modelGuide.price.standard",
  premium: "settings.modelGuide.price.premium",
};

const PRICE_CLASS: Record<PriceTier, string> = {
  free: "border-emerald-500/25 bg-emerald-500/10 text-emerald-600 dark:text-emerald-400",
  budget: "border-sky-500/25 bg-sky-500/10 text-sky-600 dark:text-sky-400",
  standard: "border-amber-500/25 bg-amber-500/10 text-amber-600 dark:text-amber-400",
  premium: "border-fuchsia-500/25 bg-fuchsia-500/10 text-fuchsia-600 dark:text-fuchsia-400",
};

function perMillion(value: string | number | undefined): number | null {
  if (value === undefined || value === null || value === "") return null;
  const parsed = typeof value === "number" ? value : Number(value);
  if (!Number.isFinite(parsed) || parsed < 0) return null;
  return Math.round(parsed * 1_000_000 * 10_000) / 10_000;
}

function formatUsd(value: number): string {
  return String(value);
}

export function ModelPriceTag({
  tier,
  pricing,
  isFree = false,
  className,
}: {
  tier?: PriceTier;
  pricing?: ModelPricing;
  isFree?: boolean;
  className?: string;
}) {
  const { t } = useI18n();
  const prompt = perMillion(pricing?.prompt);
  const completion = perMillion(pricing?.completion);
  const hasExactPrice = prompt !== null || completion !== null;
  const pricedAsFree = prompt === 0 && completion === 0;
  const showFree = isFree || pricedAsFree;
  const exactLabel =
    hasExactPrice && !pricedAsFree
      ? `${[prompt, completion]
          .filter((value): value is number => value !== null)
          .map((value) => `$${formatUsd(value)}`)
          .join(" / ")} /M`
      : null;
  const label = showFree
    ? t("settings.modelGuide.price.free")
    : (exactLabel ?? (tier ? t(PRICE_LABEL_KEYS[tier]) : null));

  if (!label) return null;

  const colorTier = showFree ? "free" : tier;

  return (
    <span
      title={hasExactPrice && !showFree ? t("settings.modelGuide.price.perMillion") : undefined}
      className={cn(
        "shrink-0 rounded-lg border px-2 py-0.5 font-mono text-xs font-semibold",
        colorTier ? PRICE_CLASS[colorTier] : "border-border/50 bg-surface-3/70 text-muted-foreground",
        className
      )}
    >
      {label}
    </span>
  );
}
