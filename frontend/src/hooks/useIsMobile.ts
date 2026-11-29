"use client";

import { useEffect, useState } from "react";
import { MD_BREAKPOINT_PX } from "@/lib/mediaQuery";

/** 响应式判断视口是否窄于 md 断点（初值恒为 false 以避免 SSR hydration mismatch）。 */
export function useIsMobile(): boolean {
  const [isMobile, setIsMobile] = useState(false);

  useEffect(() => {
    if (typeof window === "undefined" || typeof window.matchMedia !== "function") return;

    const mq = window.matchMedia(`(max-width: ${MD_BREAKPOINT_PX - 1}px)`);
    const sync = () => setIsMobile(mq.matches);
    sync();

    // MediaQueryList 在旧版 Safari / iOS 13 上只有 addListener，保留兼容分支。
    if (typeof mq.addEventListener === "function") {
      mq.addEventListener("change", sync);
      return () => mq.removeEventListener("change", sync);
    }
    mq.addListener(sync);
    return () => mq.removeListener(sync);
  }, []);

  return isMobile;
}
