"use client";

export const APP_RESUME_EVENT = "apiapia_app_resume";

let started = false;

export function startAppResumeWatcher() {
  if (started || typeof window === "undefined") return;
  started = true;

  const emit = () => window.dispatchEvent(new CustomEvent(APP_RESUME_EVENT));

  document.addEventListener("visibilitychange", () => {
    if (!document.hidden) emit();
  });
  window.addEventListener("focus", emit);
}
