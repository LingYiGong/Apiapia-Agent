"use client";

import * as React from "react";

/** 持续观察哨兵元素进入视口（提前 240px）并调用最新 onEnter；不支持 IntersectionObserver 时挂载触发一次。 */
export function useLoadMoreTrigger(
  onEnter: () => void,
  options?: { rootMargin?: string; enabled?: boolean }
): React.RefObject<HTMLDivElement> {
  const ref = React.useRef<HTMLDivElement>(null);
  const enabled = options?.enabled ?? true;
  const rootMargin = options?.rootMargin ?? "240px 0px";

  const onEnterRef = React.useRef(onEnter);
  React.useEffect(() => {
    onEnterRef.current = onEnter;
  });

  React.useEffect(() => {
    if (!enabled) return;
    const node = ref.current;
    if (!node) return;

    if (typeof IntersectionObserver === "undefined") {
      onEnterRef.current();
      return;
    }

    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((e) => e.isIntersecting)) onEnterRef.current();
      },
      { rootMargin }
    );
    observer.observe(node);
    return () => observer.disconnect();
  }, [enabled, rootMargin]);

  return ref;
}