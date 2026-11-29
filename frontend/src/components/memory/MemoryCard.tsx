"use client";

import React from "react";
import { Clock } from "lucide-react";
import { Panel } from "@/components/common/Panel";
import { cn } from "@/lib/utils";

export interface MemoryCardProps {
  text: string;
  size?: "sm" | "md";
  icon?: React.ReactNode;
  actions?: React.ReactNode;
  time?: string;
  badge?: string;
  interactive?: boolean;
  className?: string;
}

export function MemoryCard({
  text,
  size = "sm",
  icon,
  actions,
  time,
  badge,
  interactive = false,
  className,
}: MemoryCardProps) {
  const isWide = size === "md";
  const hasActions = Boolean(actions);

  return (
    <Panel
      interactive={interactive}
      className={cn(
        "group",
        isWide ? "space-y-2.5 p-4 hover:bg-card sm:p-[18px]" : "space-y-2 p-3.5",
        className
      )}
    >
      <div className="flex items-start gap-3">
        {icon}

        <p
          className={cn(
            "min-w-0 flex-1 whitespace-pre-wrap break-words font-normal leading-relaxed text-foreground/90 select-text",
            isWide ? "py-0.5 text-subhead sm:text-base" : "text-footnote"
          )}
        >
          {text}
        </p>

        {hasActions && (
          <div className="flex shrink-0 items-center gap-1 opacity-80 transition-opacity group-hover:opacity-100">
            {actions}
          </div>
        )}
      </div>

      {(time || badge) && (
        <div
          className={cn(
            "flex flex-wrap items-center gap-1.5 border-t border-border/40 pt-2 text-xs text-muted-foreground/75",
            icon && "pl-11"
          )}
        >
          {time && (
            <span className="inline-flex items-center gap-1 font-mono">
              <Clock className="h-3.5 w-3.5 shrink-0 opacity-70" />
              <span>{time}</span>
            </span>
          )}
          {badge && (
            <span className="shrink-0 select-none rounded-md bg-surface-3/60 px-1.5 py-0.5 font-normal text-xs text-muted-foreground/80">
              {badge}
            </span>
          )}
        </div>
      )}
    </Panel>
  );
}

/** 记忆卡片的标签图标方块。尺寸与 Panel.SectionHeader 一致（h-8 rounded-xl）。 */
export function MemoryCardIcon({ children }: { children: React.ReactNode }) {
  return (
    <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-primary/10 text-primary">
      {children}
    </div>
  );
}