"use client";

import React from "react";
import { Clock } from "lucide-react";
import { Panel } from "@/components/common/Panel";
import { cn } from "@/lib/utils";

/** 长期记忆卡片（记忆库与对话侧栏共用，元信息统一置于底部）。 */

export interface MemoryCardProps {
  text: string;
  /**
   * 正文尺寸。侧栏 / 移动抽屉只有 256–288px 宽，用 sm；
   * 记忆库有 max-w-3xl，用 md。
   */
  size?: "sm" | "md";
  /** 左侧图标方块 */
  icon?: React.ReactNode;
  /** 顶部右侧操作区（记忆库的编辑 / 删除） */
  actions?: React.ReactNode;
  /** 时间。传了才渲染底部元信息行 */
  time?: string;
  /** 时间右侧的状态徽章，如「已编辑」「已向量化」 */
  badge?: string;
  /** hover 时给一个边框反馈 */
  interactive?: boolean;
  className?: string;
}

/** 长期记忆卡片组件 */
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

        {/* 正文：flex-1 让它吃掉剩余宽度，操作按钮才能稳定贴在右侧。
            min-w-0 是必要的 —— 没有它，长英文单词/URL 会把 flex 容器撑宽，
            顶掉右侧按钮。 */}
        <p
          className={cn(
            "min-w-0 flex-1 whitespace-pre-wrap break-words font-normal leading-relaxed text-foreground/90 select-text",
            // 正文在窄栏与宽列表之间差 2px，这个差异是有意的；
            // 但行高、字重、颜色、换行策略必须一致，否则两边观感会分叉。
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
        /*
         * 有图标时给 pl-11，让时间戳与上方的正文左边缘对齐（图标 32px + gap 12px）；
         * 侧栏不传图标，此时不加缩进，否则时间戳会比正文凭空右移一截。
         */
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