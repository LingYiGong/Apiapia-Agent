"use client";

import React from "react";
import { useTheme, type Theme } from "@/lib/theme";
import { THEME_LABEL_KEYS_LONG } from "@/components/common/ThemeSegments";
import { useI18n } from "@/i18n";
import { type LucideIcon, Sun, Moon, Monitor, Check } from "lucide-react";
import { Button } from "@/components/ui/button";
import { ActionTooltip } from "@/components/common/ActionTooltip";
import { cn } from "@/lib/utils";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import {
  menuItemClass,
  menuSeparatorClass,
} from "@/components/common/surfaces";

const THEME_ICON: Record<Theme, LucideIcon> = {
  system: Monitor,
  light: Sun,
  dark: Moon,
};

export interface ThemeToggleProps {
  className?: string;
  variant?: "outline" | "ghost";
}

/** 紧凑的主题切换入口（下拉列表形态） */
export const ThemeToggle: React.FC<ThemeToggleProps> = ({
  className,
  variant = "outline",
}) => {
  const { theme, resolvedTheme, setTheme } = useTheme();
  const { t } = useI18n();
  const currentLabel = t(THEME_LABEL_KEYS_LONG[theme] ?? "common.theme.system");
  const triggerLabel = t("settings.themeToggle.tooltip", { current: currentLabel });

  const icon =
    theme === "system" ? (
      <Monitor className="h-4 w-4" />
    ) : resolvedTheme === "light" ? (
      <Sun className="h-4 w-4 text-amber-500" />
    ) : (
      <Moon className="h-4 w-4 text-indigo-400" />
    );

  // The tooltip wraps the trigger rather than sitting inside it: Radix's
  // `asChild` chain has to reach a real DOM element, and DropdownMenuTrigger
  // already forwards ref/props down to its own child.
  const trigger = (
    <Button
      variant={variant === "ghost" ? "ghost" : "outline"}
      size="icon"
      className={cn(className)}
    >
      {icon}
      <span className="sr-only">{t("settings.themeToggle.sr")}</span>
    </Button>
  );

  return (
    <DropdownMenu>
      <ActionTooltip label={triggerLabel}>
        <DropdownMenuTrigger asChild>{trigger}</DropdownMenuTrigger>
      </ActionTooltip>
      <DropdownMenuContent
        align="end"
        sideOffset={8}
        collisionPadding={12}
      >
        <DropdownMenuLabel className="px-2 py-1 text-xs font-semibold uppercase tracking-wider text-muted-foreground">
          {t("settings.themeToggle.heading")}
        </DropdownMenuLabel>
        <DropdownMenuSeparator className={menuSeparatorClass} />
        {(Object.keys(THEME_ICON) as Theme[]).map((value) => {
          const Icon = THEME_ICON[value];
          const isSelected = theme === value;
          return (
            <DropdownMenuItem
              key={value}
              onClick={() => setTheme(value)}
              className={cn(
                menuItemClass,
                isSelected
                  ? "bg-primary/10 font-semibold text-primary hover:bg-primary/15 data-[highlighted]:bg-primary/15"
                  : "text-foreground/80"
              )}
            >
              <Icon
                className={cn(
                  "h-4 w-4",
                  value === "light" && "text-amber-500",
                  value === "dark" && "text-indigo-400"
                )}
              />
              <span>{t(THEME_LABEL_KEYS_LONG[value])}</span>
              {isSelected && <Check className="ml-auto h-4 w-4 shrink-0 text-primary" />}
            </DropdownMenuItem>
          );
        })}
      </DropdownMenuContent>
    </DropdownMenu>
  );
};
