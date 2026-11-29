"use client";

/** 应用从后台回到前台时广播的自定义事件名 */
export const APP_RESUME_EVENT = "apiapia_app_resume";

let started = false;

/** 监听浏览器/PWA 回到前台并广播 APP_RESUME_EVENT（`started` 守卫防止 StrictMode 重复注册）。 */
export function startAppResumeWatcher() {
  if (started || typeof window === "undefined") return;
  started = true;

  const emit = () => window.dispatchEvent(new CustomEvent(APP_RESUME_EVENT));

  document.addEventListener("visibilitychange", () => {
    if (!document.hidden) emit();
  });
  window.addEventListener("focus", emit);
}