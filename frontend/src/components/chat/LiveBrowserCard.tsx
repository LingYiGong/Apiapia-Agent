"use client";

import React from "react";
import { Globe, Maximize2, MousePointerClick } from "lucide-react";
import { useI18n } from "@/i18n";
import { getBrowserFrameUrl } from "@/lib/api";
import type { BrowserFrameState } from "@/types";
import { cn } from "@/lib/utils";

export interface LiveBrowserCardProps {
  frame: BrowserFrameState;
  isLive?: boolean;
  onOpenTakeover: (frame: BrowserFrameState) => void;
  className?: string;
}

function displayHost(url: string): string {
  if (!url) return "";
  try {
    const parsed = new URL(url);
    return `${parsed.hostname}${parsed.pathname === "/" ? "" : parsed.pathname}`.slice(0, 64);
  } catch {
    return url.slice(0, 64);
  }
}

/**
 * Compact Muse-style live browser preview card embedded directly in the chat timeline.
 * Clicking it opens the interactive remote browser modal where the user can take over control.
 */
export const LiveBrowserCard: React.FC<LiveBrowserCardProps> = ({
  frame,
  isLive = false,
  onOpenTakeover,
  className,
}) => {
  const { t } = useI18n();
  const imgSrc =
    frame.preview_data_url ||
    getBrowserFrameUrl(frame.session_id, false, frame.frame_seq || 1);

  return (
    <div
      role="button"
      tabIndex={0}
      onClick={() => onOpenTakeover(frame)}
      onKeyDown={(e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          onOpenTakeover(frame);
        }
      }}
      className={cn(
        "group relative w-full max-w-md cursor-pointer overflow-hidden rounded-2xl border border-border/80 bg-card shadow-sm transition-all hover:border-primary/50 hover:shadow-md focus:outline-none focus:ring-2 focus:ring-primary/40",
        className
      )}
    >
      {/* Top browser chrome bar */}
      <div className="flex items-center justify-between gap-2 border-b border-border/60 bg-surface-2/80 px-3 py-2">
        <div className="flex min-w-0 items-center gap-2">
          <div className="flex shrink-0 items-center gap-1">
            <span className="h-2 w-2 rounded-full bg-rose-400/80" />
            <span className="h-2 w-2 rounded-full bg-amber-400/80" />
            <span className="h-2 w-2 rounded-full bg-emerald-400/80" />
          </div>
          <div className="flex min-w-0 items-center gap-1.5 rounded-md bg-background/80 px-2 py-0.5 text-2xs text-muted-foreground border border-border/50">
            <span
              className={cn(
                "h-1.5 w-1.5 shrink-0 rounded-full",
                frame.paused_by_user
                  ? "bg-amber-500 animate-pulse"
                  : isLive
                  ? "bg-emerald-500 animate-pulse"
                  : "bg-muted-foreground/50"
              )}
            />
            <Globe className="h-3 w-3 shrink-0 text-primary/80" />
            <span className="truncate font-mono" title={frame.url}>
              {displayHost(frame.url) || frame.title || "Browser"}
            </span>
          </div>
        </div>

        <span className="inline-flex shrink-0 items-center gap-1 rounded-full bg-primary/10 px-2 py-0.5 text-2xs font-medium text-primary transition-colors group-hover:bg-primary group-hover:text-primary-foreground">
          <MousePointerClick className="h-3 w-3" />
          <span>
            {frame.paused_by_user
              ? t("chat.browser.takingOverBadge")
              : t("chat.browser.clickToInteract")}
          </span>
        </span>
      </div>

      {/* Live preview frame */}
      <div className="relative aspect-[16/10] w-full overflow-hidden bg-muted/40">
        {imgSrc ? (
          /* eslint-disable-next-line @next/next/no-img-element */
          <img
            src={imgSrc}
            alt={frame.title || frame.url || "Browser preview"}
            className="h-full w-full object-cover object-top transition-transform duration-300 group-hover:scale-[1.01]"
          />
        ) : (
          <div className="flex h-full w-full items-center justify-center text-xs text-muted-foreground">
            {t("chat.browser.loadingFrame")}
          </div>
        )}

        {/* Subtle bottom gradient + hover cue */}
        <div className="pointer-events-none absolute inset-x-0 bottom-0 flex items-center justify-between bg-gradient-to-t from-black/70 via-black/30 to-transparent px-3 pb-2 pt-6 text-white">
          <span className="truncate text-xs font-medium drop-shadow-sm">
            {frame.title || displayHost(frame.url)}
          </span>
          <span className="inline-flex shrink-0 items-center gap-1 rounded-md bg-white/15 px-1.5 py-0.5 text-2xs backdrop-blur-sm">
            <Maximize2 className="h-3 w-3" />
            <span>{isLive ? t("chat.browser.liveLabel") : t("chat.browser.openWindow")}</span>
          </span>
        </div>
      </div>
    </div>
  );
};
