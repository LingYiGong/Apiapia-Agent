"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useAuth } from "@/lib/auth";
import { apiRequest } from "@/lib/api";
import type { NotificationListResponse } from "@/types";
import { ThemeToggle } from "@/components/common/ThemeToggle";
import { LanguageButton } from "@/components/common/LanguageSwitcher";
import { Button } from "@/components/ui/button";
import { BrandLogo } from "@/components/common/BrandLogo";
import { UserAvatarMenu } from "@/components/layout/UserAvatarDropdown";
import { cn } from "@/lib/utils";
import { Plus } from "lucide-react";
import {
  ACCOUNT_MENU_ITEMS,
  DESKTOP_NAV_ITEMS,
  MOBILE_TAB_ITEMS,
  navLabels,
  type MobileTab,
} from "@/config/navigation";
import { useI18n } from "@/i18n";
import { useActiveNav } from "@/hooks/useActiveNav";

export interface DesktopNavbarProps {
  className?: string;
}

/**
 * Desktop Top Header (56px)
 * Shown only on md+ screens. 高度引用 --header-h-desktop。
 */
export const DesktopNavbar: React.FC<DesktopNavbarProps> = ({ className }) => {
  const { user } = useAuth();
  const { isActive, ariaCurrent } = useActiveNav();
  const { t } = useI18n();
  const [unreadTasks, setUnreadTasks] = useState(0);

  useEffect(() => {
    if (!user) {
      setUnreadTasks(0);
      return;
    }
    let cancelled = false;
    const fetchUnread = async () => {
      try {
        const res = await apiRequest<NotificationListResponse>(
          "/tasks/notifications?unread_only=true&limit=1"
        );
        if (!cancelled) setUnreadTasks(Number(res?.unread_count || 0));
      } catch {
        // silent background poll
      }
    };
    fetchUnread();
    const timer = window.setInterval(fetchUnread, 60000);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [user]);

  return (
    <header
      className={cn(
        "hidden h-[var(--header-h-desktop)] shrink-0 flex-nowrap items-center justify-between border-b border-border/70 bg-background/80 pl-[max(0.75rem,var(--sal))] pr-[max(0.75rem,var(--sar))] backdrop-blur-xl sm:pl-[max(1rem,var(--sal))] sm:pr-[max(1rem,var(--sar))] md:flex md:min-w-0 md:shrink",
        className
      )}
    >
      <div className="flex min-w-0 shrink items-center gap-2 md:gap-3 lg:gap-6">
        <Link href="/chat" className="flex shrink-0 items-center font-bold tracking-wide">
          <BrandLogo
            size={32}
            showText
            className="shadow-xs"
            textClassName="max-w-[110px] text-base sm:max-w-none"
          />
        </Link>

        <nav className="hidden min-w-0 shrink items-center gap-0.5 overflow-x-auto no-scrollbar md:flex lg:gap-1">
          {DESKTOP_NAV_ITEMS.map((item) => {
            const Icon = item.Icon;
            const active = isActive(item.id);
            const labels = navLabels(item, t);
            return (
              <Button
                key={item.id}
                variant={active ? "secondary" : "ghost"}
                size="sm"
                asChild
                className={cn("shrink-0 whitespace-nowrap", active && "font-semibold")}
              >
                <Link href={item.href} aria-current={ariaCurrent(item.id)}>
                  <Icon className="h-4 w-4 shrink-0" />
                  {/* 两个 span 始终同时存在于 DOM，屏幕阅读器会把
                      「对话对话」「记忆库记忆」连着念两遍；给短标签加
                      aria-hidden，只让完整标签参与无障碍名称。 */}
                  <span className="hidden lg:inline">{labels.label}</span>
                  <span className="lg:hidden" aria-hidden="true">
                    {labels.shortLabel}
                  </span>
                  {item.id === "tasks" && unreadTasks > 0 && (
                    <span className="ml-1 inline-flex h-4 min-w-[16px] items-center justify-center rounded-full bg-destructive px-1 text-[10px] font-bold leading-none text-destructive-foreground">
                      {unreadTasks > 99 ? "99+" : unreadTasks}
                    </span>
                  )}
                </Link>
              </Button>
            );
          })}
        </nav>
      </div>

      <div className="flex shrink-0 items-center gap-1.5 sm:gap-2 lg:gap-3">
        <LanguageButton />
        <ThemeToggle />
        {user && <UserAvatarMenu variant="desktop" />}
      </div>
    </header>
  );
};

export interface MobileTabBarProps {
  activeMobileTab?: MobileTab;
  onSelectMobileTab?: (tab: MobileTab) => void;
  onNewChat?: () => void;
  className?: string;
}

/** 移动端底部导航栏（仅加原始安全区 --sab，避免在无刘海设备上多出空白）。 */
export const MobileTabBar: React.FC<MobileTabBarProps> = ({
  activeMobileTab = "chat",
  onSelectMobileTab,
  onNewChat,
  className,
}) => {
  const router = useRouter();
  const { t } = useI18n();

  const handleMobileTabClick = (tab: MobileTab) => {
    if (tab === "chat" && activeMobileTab === "chat") {
      // 已在对话页时再次点击 = 新建对话
      if (onNewChat) {
        onNewChat();
      } else {
        router.push("/chat");
      }
      return;
    }

    const target = MOBILE_TAB_ITEMS.find((i) => i.id === tab);
    if (onSelectMobileTab) {
      onSelectMobileTab(tab);
    } else {
      router.push(target ? target.mobileHref : "/chat");
    }
  };

  const isChatActive = activeMobileTab === "chat";

  return (
    <nav
      aria-label={t("common.a11y.mobileTabBar")}
      className={cn(
        "z-30 w-full shrink-0 select-none border-t border-border/40 bg-background/90 pb-[var(--sab)] backdrop-blur-xl transition-colors md:hidden",
        className
      )}
    >
      <div className="flex h-[var(--tabbar-h)] w-full items-center justify-around pl-[max(0.5rem,var(--sal))] pr-[max(0.5rem,var(--sar))]">
        {MOBILE_TAB_ITEMS.map((item) => {
          const active = activeMobileTab === item.id;
          // 对话页激活时换成「新建」图标 + 文案，点击即新建；
          // 视觉隐藏两份文案，避免读屏在切换瞬间读到两个不同标签。
          const Icon = item.id === "chat" && isChatActive ? Plus : item.Icon;
          const labels = navLabels(item, t);
          return (
            <button
              key={item.id}
              type="button"
              aria-current={active ? "page" : undefined}
              onClick={() => handleMobileTabClick(item.id)}
              className={cn(
                "flex h-full flex-1 cursor-pointer flex-col items-center justify-center gap-0.5 py-0.5 text-2xs transition-transform active:scale-95 touch-manipulation",
                active
                  ? "font-semibold text-primary"
                  : "font-medium text-muted-foreground/75 hover:text-foreground"
              )}
            >
              <Icon
                className={cn(
                  "h-5 w-5 shrink-0 transition-transform",
                  active ? "scale-105 stroke-[2.2px]" : "stroke-[1.8px]"
                )}
              />
              {item.id === "chat" ? (
                <>
                  <span className="leading-tight" aria-hidden="true">
                    {isChatActive ? t("chat.history.newChatShort") : labels.label}
                  </span>
                  <span className="sr-only">
                    {isChatActive ? t("chat.history.newChat") : labels.label}
                  </span>
                </>
              ) : (
                <span className="leading-tight">{labels.label}</span>
              )}
            </button>
          );
        })}
      </div>
    </nav>
  );
};

/** 账号菜单项的重导出，供只需要「有哪些二级入口」的调用点使用。 */
export { ACCOUNT_MENU_ITEMS };
