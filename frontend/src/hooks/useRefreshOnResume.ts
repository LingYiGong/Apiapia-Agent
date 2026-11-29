"use client";

import { useEffect, useRef } from "react";
import { APP_RESUME_EVENT } from "@/lib/appResume";

interface RefreshOnResumeOptions {
  enabled?: boolean;
  visible?: boolean;
  minIntervalMs?: number;
}

/** Refreshes on app resume or tab switch; skips initial mount. */
export function useRefreshOnResume(
  refresh: () => void | Promise<void>,
  { enabled = true, visible = true, minIntervalMs = 2000 }: RefreshOnResumeOptions = {}
) {
  const refreshRef = useRef(refresh);
  refreshRef.current = refresh;
  const lastRunRef = useRef(0);
  const enabledRef = useRef(enabled);
  enabledRef.current = enabled;

  const run = () => {
    if (!enabledRef.current) return;
    const now = Date.now();
    if (now - lastRunRef.current < minIntervalMs) return;
    lastRunRef.current = now;
    void refreshRef.current();
  };
  const runRef = useRef(run);
  runRef.current = run;

  useEffect(() => {
    if (!enabled) return;
    const handler = () => runRef.current();
    window.addEventListener(APP_RESUME_EVENT, handler);
    return () => window.removeEventListener(APP_RESUME_EVENT, handler);
  }, [enabled]);

  const seenVisibleRef = useRef(false);
  useEffect(() => {
    if (!visible) return;
    // 首帧交给各视图自己的 mount effect，这里只负责「再次可见」。
    if (seenVisibleRef.current) runRef.current();
    else seenVisibleRef.current = true;
  }, [visible]);
}