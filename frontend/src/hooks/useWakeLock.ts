"use client";

import { useEffect, useRef, useCallback } from "react";
import { isWakeLockSupported } from "@/lib/wakeLock";
import { APP_RESUME_EVENT } from "@/lib/appResume";

interface UseWakeLockOptions {
  /**
   * 是否处于模型回复状态（等待响应、流式生成或重新生成）。
   * 为 true 时自动申请屏幕常亮；为 false 时立即释放，恢复手机系统默认息屏逻辑。
   */
  active: boolean;
}

/** 模型生成期间（active=true）静默申请 Wake Lock 保持常亮，结束或切后台时自动释放/重锁。 */
export function useWakeLock({ active }: UseWakeLockOptions) {
  const sentinelRef = useRef<WakeLockSentinel | null>(null);
  const isAcquiringRef = useRef(false);
  const activeRef = useRef(active);
  activeRef.current = active;

  const requestLock = useCallback(async () => {
    if (!isWakeLockSupported()) return;
    if (!activeRef.current) return;
    if (typeof document !== "undefined" && document.visibilityState !== "visible") return;

    if (sentinelRef.current && !sentinelRef.current.released) {
      return;
    }
    if (isAcquiringRef.current) return;

    try {
      isAcquiringRef.current = true;
      const sentinel = await navigator.wakeLock.request("screen");
      sentinelRef.current = sentinel;

      sentinel.addEventListener("release", () => {
        if (sentinelRef.current === sentinel) {
          sentinelRef.current = null;
        }
      });
    } catch {
      // 省电模式或系统策略拒绝时静默降级
    } finally {
      isAcquiringRef.current = false;
    }
  }, []);

  const releaseLock = useCallback(async () => {
    try {
      if (sentinelRef.current && !sentinelRef.current.released) {
        await sentinelRef.current.release();
      }
    } catch {
      // 静默处理释放异常
    } finally {
      sentinelRef.current = null;
    }
  }, []);

  // 当处于回复状态时申请屏幕常亮，回复结束立即释放锁
  useEffect(() => {
    if (active) {
      void requestLock();
    } else {
      void releaseLock();
    }
  }, [active, requestLock, releaseLock]);

  // 当用户在回复过程中切出再切回时，若仍在回复则重新申请常亮锁
  useEffect(() => {
    const handleResume = () => {
      if (activeRef.current) {
        void requestLock();
      }
    };

    window.addEventListener(APP_RESUME_EVENT, handleResume);

    const handleVisibilityChange = () => {
      if (document.visibilityState === "visible" && activeRef.current) {
        void requestLock();
      }
    };
    document.addEventListener("visibilitychange", handleVisibilityChange);

    return () => {
      window.removeEventListener(APP_RESUME_EVENT, handleResume);
      document.removeEventListener("visibilitychange", handleVisibilityChange);
      void releaseLock();
    };
  }, [requestLock, releaseLock]);
}
