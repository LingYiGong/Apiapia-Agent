"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import {
  Dialog,
  DialogContent,
  DialogTitle,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useI18n } from "@/i18n";
import { apiRequest, getBrowserFrameUrl } from "@/lib/api";
import type { BrowserFrameState } from "@/types";
import { toast } from "sonner";
import { cn } from "@/lib/utils";
import {
  ArrowDown,
  ArrowLeft,
  ArrowRight,
  ArrowUp,
  CornerDownLeft,
  Globe,
  Hand,
  Play,
  Power,
  RefreshCw,
  RotateCw,
  Send,
} from "lucide-react";

export interface BrowserTakeoverModalProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  session: BrowserFrameState | null;
  onSessionUpdate?: (updated: BrowserFrameState) => void;
}

interface ClickRipple {
  id: number;
  xPct: number;
  yPct: number;
}

export const BrowserTakeoverModal: React.FC<BrowserTakeoverModalProps> = ({
  open,
  onOpenChange,
  session,
  onSessionUpdate,
}) => {
  const { t } = useI18n();

  const [state, setState] = useState<BrowserFrameState | null>(session);
  const [frameSrc, setFrameSrc] = useState<string>("");
  const [urlInput, setUrlInput] = useState<string>("");
  const [typeInput, setTypeInput] = useState<string>("");
  const [busy, setBusy] = useState<boolean>(false);
  const [expired, setExpired] = useState<boolean>(false);
  const [ripples, setRipples] = useState<ClickRipple[]>([]);

  const imgRef = useRef<HTMLImageElement | null>(null);
  const wheelTimerRef = useRef<number | null>(null);
  const wheelDeltaRef = useRef<number>(0);
  const busyRef = useRef<boolean>(false);
  busyRef.current = busy;

  const sessionId = session?.session_id || "";

  // Sync incoming session prop when modal opens
  useEffect(() => {
    if (!open || !session) return;
    setState(session);
    setUrlInput(session.url || "");
    setExpired(false);
    if (session.preview_data_url) {
      setFrameSrc(session.preview_data_url);
    } else if (session.session_id) {
      setFrameSrc(getBrowserFrameUrl(session.session_id, true, Date.now()));
    }
  }, [open, session?.session_id]);

  // Also absorb live preview updates pushed from SSE while modal is open and user is NOT actively mid-action
  useEffect(() => {
    if (!open || !session || busyRef.current) return;
    if (session.session_id === state?.session_id && session.preview_data_url) {
      if ((session.frame_seq || 0) > (state?.frame_seq || 0)) {
        setState((prev) => ({ ...(prev || session), ...session }));
        setFrameSrc(session.preview_data_url);
        if (session.url) setUrlInput(session.url);
      }
    }
  }, [open, session, state?.frame_seq, state?.session_id]);

  // Periodic live frame + state refresh while modal is open
  useEffect(() => {
    if (!open || !sessionId || expired) return;
    let cancelled = false;

    const refresh = async () => {
      if (cancelled || busyRef.current) return;
      try {
        const remote = await apiRequest<BrowserFrameState>(`/browser/sessions/${sessionId}`);
        if (cancelled) return;
        setState((prev) => ({ ...(prev || remote), ...remote }));
        if (remote.url && document.activeElement?.getAttribute("data-browser-url") !== "true") {
          setUrlInput(remote.url);
        }
        setFrameSrc(getBrowserFrameUrl(sessionId, true, Date.now()));
      } catch (err: any) {
        if (!cancelled && err?.status === 404) {
          setExpired(true);
        }
      }
    };

    refresh();
    const timer = window.setInterval(refresh, 1400);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [open, sessionId, expired]);

  const sendAction = useCallback(
    async (payload: Record<string, any>) => {
      if (!sessionId || expired) return;
      setBusy(true);
      try {
        const res = await apiRequest<BrowserFrameState & { frame_data_url?: string }>(
          `/browser/sessions/${sessionId}/action`,
          {
            method: "POST",
            body: JSON.stringify(payload),
          }
        );
        const nextFrame: BrowserFrameState = {
          session_id: res.session_id || sessionId,
          url: res.url || state?.url || "",
          title: res.title || state?.title || "",
          frame_seq: res.frame_seq,
          paused_by_user: res.paused_by_user,
          in_agent_turn: res.in_agent_turn,
          viewport_width: res.viewport_width || 1280,
          viewport_height: res.viewport_height || 800,
          preview_data_url: res.frame_data_url || state?.preview_data_url,
        };
        setState(nextFrame);
        if (nextFrame.url) setUrlInput(nextFrame.url);
        if (res.frame_data_url) setFrameSrc(res.frame_data_url);
        onSessionUpdate?.(nextFrame);
      } catch (err: any) {
        if (err?.status === 404) {
          setExpired(true);
        } else {
          toast.error(err?.message || t("chat.browser.actionFailed"));
        }
      } finally {
        setBusy(false);
      }
    },
    [sessionId, expired, state, onSessionUpdate, t]
  );

  const handleToggleTakeover = async () => {
    if (!sessionId || expired) return;
    setBusy(true);
    try {
      const endpoint = state?.paused_by_user
        ? `/browser/sessions/${sessionId}/resume`
        : `/browser/sessions/${sessionId}/takeover`;
      const res = await apiRequest<BrowserFrameState>(endpoint, { method: "POST" });
      const merged = { ...(state || res), ...res };
      setState(merged);
      onSessionUpdate?.(merged);
      toast.success(
        res.paused_by_user
          ? t("chat.browser.takeoverStarted")
          : t("chat.browser.takeoverResumed")
      );
    } catch (err: any) {
      if (err?.status === 404) {
        setExpired(true);
      } else {
        toast.error(err?.message || t("chat.browser.actionFailed"));
      }
    } finally {
      setBusy(false);
    }
  };

  const handleCloseSession = async () => {
    if (!sessionId) {
      onOpenChange(false);
      return;
    }
    try {
      await apiRequest(`/browser/sessions/${sessionId}`, { method: "DELETE" });
      setExpired(true);
      toast.success(t("chat.browser.sessionClosed"));
      onOpenChange(false);
    } catch {
      onOpenChange(false);
    }
  };

  const computeViewportCoords = (e: React.MouseEvent<HTMLImageElement>) => {
    const img = imgRef.current;
    if (!img) return null;
    const rect = img.getBoundingClientRect();
    if (rect.width <= 0 || rect.height <= 0) return null;
    const relX = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
    const relY = Math.max(0, Math.min(1, (e.clientY - rect.top) / rect.height));
    const vw = state?.viewport_width || 1280;
    const vh = state?.viewport_height || 800;
    return {
      x: Math.round(relX * vw),
      y: Math.round(relY * vh),
      xPct: relX * 100,
      yPct: relY * 100,
    };
  };

  const spawnRipple = (xPct: number, yPct: number) => {
    const id = Date.now() + Math.random();
    setRipples((prev) => [...prev.slice(-3), { id, xPct, yPct }]);
    window.setTimeout(() => {
      setRipples((prev) => prev.filter((r) => r.id !== id));
    }, 550);
  };

  const handleImageClick = (e: React.MouseEvent<HTMLImageElement>) => {
    if (busy || expired) return;
    const coords = computeViewportCoords(e);
    if (!coords) return;
    spawnRipple(coords.xPct, coords.yPct);
    void sendAction({ action: "click", x: coords.x, y: coords.y });
  };

  const handleImageDoubleClick = (e: React.MouseEvent<HTMLImageElement>) => {
    if (busy || expired) return;
    const coords = computeViewportCoords(e);
    if (!coords) return;
    spawnRipple(coords.xPct, coords.yPct);
    void sendAction({ action: "dblclick", x: coords.x, y: coords.y });
  };

  const handleWheel = (e: React.WheelEvent<HTMLDivElement>) => {
    if (expired) return;
    wheelDeltaRef.current += e.deltaY;
    if (wheelTimerRef.current !== null) return;
    wheelTimerRef.current = window.setTimeout(() => {
      const dy = Math.round(wheelDeltaRef.current);
      wheelDeltaRef.current = 0;
      wheelTimerRef.current = null;
      if (Math.abs(dy) >= 20 && !busyRef.current) {
        void sendAction({ action: "scroll", delta_x: 0, delta_y: dy });
      }
    }, 180);
  };

  const handleNavigateSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!urlInput.trim()) return;
    void sendAction({ action: "goto", url: urlInput.trim() });
  };

  const handleTypeSubmit = (pressEnter: boolean) => {
    if (!typeInput && !pressEnter) return;
    const text = typeInput;
    setTypeInput("");
    if (text) {
      void sendAction({ action: "type", text, press_enter: pressEnter });
    } else if (pressEnter) {
      void sendAction({ action: "press", key: "Enter" });
    }
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="flex max-h-[94vh] w-[96vw] max-w-5xl flex-col gap-0 overflow-hidden p-0">
        <DialogTitle className="sr-only">
          {state?.title || t("chat.browser.modalTitle")}
        </DialogTitle>

        {/* Top Browser Toolbar */}
        <div className="flex flex-wrap items-center gap-2 border-b border-border/70 bg-surface-2/80 px-3 py-2.5 pr-11">
          <div className="flex items-center gap-1">
            <Button
              type="button"
              size="icon"
              variant="ghost"
              className="h-8 w-8"
              disabled={busy || expired}
              onClick={() => void sendAction({ action: "back" })}
              title={t("chat.message.toolBrowserBack")}
            >
              <ArrowLeft className="h-4 w-4" />
            </Button>
            <Button
              type="button"
              size="icon"
              variant="ghost"
              className="h-8 w-8"
              disabled={busy || expired}
              onClick={() => void sendAction({ action: "forward" })}
            >
              <ArrowRight className="h-4 w-4" />
            </Button>
            <Button
              type="button"
              size="icon"
              variant="ghost"
              className="h-8 w-8"
              disabled={busy || expired}
              onClick={() => void sendAction({ action: "reload" })}
            >
              <RefreshCw className={cn("h-3.5 w-3.5", busy && "animate-spin")} />
            </Button>
          </div>

          {/* URL Bar */}
          <form onSubmit={handleNavigateSubmit} className="flex min-w-[180px] flex-1 items-center gap-1.5">
            <div className="relative flex-1">
              <Globe className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-muted-foreground" />
              <Input
                data-browser-url="true"
                value={urlInput}
                onChange={(e) => setUrlInput(e.target.value)}
                disabled={expired}
                placeholder="https://..."
                className="h-8 pl-8 pr-2 font-mono text-xs"
              />
            </div>
          </form>

          {/* Takeover / Resume + Close Session */}
          <div className="flex items-center gap-1.5">
            {!expired && (
              <Button
                type="button"
                size="sm"
                variant={state?.paused_by_user ? "default" : "secondary"}
                disabled={busy}
                onClick={handleToggleTakeover}
                className={cn(
                  "h-8 gap-1.5 text-xs",
                  state?.paused_by_user
                    ? "bg-emerald-600 text-white hover:bg-emerald-700"
                    : "border border-amber-500/40 bg-amber-500/10 text-amber-700 hover:bg-amber-500/20 dark:text-amber-300"
                )}
              >
                {state?.paused_by_user ? (
                  <>
                    <Play className="h-3.5 w-3.5" />
                    <span>{t("chat.browser.handBackToAi")}</span>
                  </>
                ) : (
                  <>
                    <Hand className="h-3.5 w-3.5" />
                    <span>{t("chat.browser.takeOverControl")}</span>
                  </>
                )}
              </Button>
            )}

            <Button
              type="button"
              size="icon"
              variant="ghost"
              className="h-8 w-8 text-muted-foreground hover:text-destructive"
              onClick={handleCloseSession}
              title={t("chat.browser.closeBrowser")}
            >
              <Power className="h-4 w-4" />
            </Button>
          </div>
        </div>

        {/* Takeover Status Strip */}
        <div
          className={cn(
            "flex items-center justify-between gap-2 border-b border-border/50 px-3 py-1.5 text-xs",
            expired
              ? "bg-muted/60 text-muted-foreground"
              : state?.paused_by_user
              ? "bg-amber-500/10 text-amber-800 dark:text-amber-200"
              : "bg-primary/5 text-muted-foreground"
          )}
        >
          <span className="truncate">
            {expired
              ? t("chat.browser.sessionExpiredHint")
              : state?.paused_by_user
              ? t("chat.browser.takeoverBanner")
              : t("chat.browser.directClickHint")}
          </span>
          {busy && (
            <span className="inline-flex shrink-0 items-center gap-1 font-mono text-2xs text-primary">
              <RotateCw className="h-3 w-3 animate-spin" />
              <span>{t("chat.message.toolRunning")}</span>
            </span>
          )}
        </div>

        {/* Interactive Webpage Viewport */}
        <div
          onWheel={handleWheel}
          className="relative flex flex-1 items-center justify-center overflow-auto bg-neutral-950/90 p-2 sm:p-3"
        >
          {expired ? (
            <div className="flex flex-col items-center justify-center gap-2 py-16 text-center text-sm text-neutral-300">
              <Globe className="h-10 w-10 text-neutral-500" />
              <p className="font-medium">{t("chat.browser.sessionExpiredTitle")}</p>
              <p className="max-w-sm text-xs text-neutral-400">
                {t("chat.browser.sessionExpiredHint")}
              </p>
            </div>
          ) : (
            <div className="relative mx-auto w-full max-w-[1024px] aspect-[16/10] select-none overflow-hidden rounded-lg border border-white/10 bg-black shadow-2xl">
              {frameSrc ? (
                /* eslint-disable-next-line @next/next/no-img-element */
                <img
                  ref={imgRef}
                  src={frameSrc}
                  alt={state?.title || "Live remote browser"}
                  draggable={false}
                  onClick={handleImageClick}
                  onDoubleClick={handleImageDoubleClick}
                  className={cn(
                    "h-full w-full object-contain",
                    busy ? "cursor-wait opacity-95" : "cursor-pointer"
                  )}
                />
              ) : (
                <div className="flex h-full w-full items-center justify-center text-sm text-neutral-400">
                  <RotateCw className="mr-2 h-4 w-4 animate-spin" />
                  {t("chat.browser.loadingFrame")}
                </div>
              )}

              {/* Click feedback ripples */}
              {ripples.map((r) => (
                <span
                  key={r.id}
                  style={{ left: `${r.xPct}%`, top: `${r.yPct}%` }}
                  className="pointer-events-none absolute h-6 w-6 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-primary bg-primary/30 animate-ping"
                />
              ))}
            </div>
          )}
        </div>

        {/* Bottom Interactive Typing & Scroll Controls (works great on desktop & mobile) */}
        {!expired && (
          <div className="flex flex-wrap items-center gap-2 border-t border-border/70 bg-surface-2/80 px-3 py-2">
            <div className="flex min-w-[200px] flex-1 items-center gap-1.5">
              <Input
                value={typeInput}
                onChange={(e) => setTypeInput(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.shiftKey) {
                    e.preventDefault();
                    handleTypeSubmit(true);
                  }
                }}
                disabled={busy}
                placeholder={t("chat.browser.typePlaceholder")}
                className="h-8 text-xs"
              />
              <Button
                type="button"
                size="sm"
                variant="outline"
                disabled={busy || !typeInput}
                onClick={() => handleTypeSubmit(false)}
                className="h-8 gap-1 px-2.5 text-xs"
              >
                <Send className="h-3 w-3" />
                <span className="hidden sm:inline">{t("chat.browser.sendText")}</span>
              </Button>
              <Button
                type="button"
                size="sm"
                disabled={busy}
                onClick={() => handleTypeSubmit(true)}
                className="h-8 gap-1 px-2.5 text-xs"
                title="Enter"
              >
                <CornerDownLeft className="h-3 w-3" />
                <span className="hidden sm:inline">{t("chat.browser.sendEnter")}</span>
              </Button>
            </div>

            <div className="flex items-center gap-1">
              <Button
                type="button"
                size="sm"
                variant="ghost"
                disabled={busy}
                onClick={() => void sendAction({ action: "press", key: "Backspace" })}
                className="h-8 px-2 font-mono text-2xs"
              >
                ⌫
              </Button>
              <Button
                type="button"
                size="sm"
                variant="ghost"
                disabled={busy}
                onClick={() => void sendAction({ action: "press", key: "Tab" })}
                className="h-8 px-2 font-mono text-2xs"
              >
                Tab
              </Button>
              <Button
                type="button"
                size="sm"
                variant="ghost"
                disabled={busy}
                onClick={() => void sendAction({ action: "press", key: "Escape" })}
                className="h-8 px-2 font-mono text-2xs"
              >
                Esc
              </Button>
              <Button
                type="button"
                size="icon"
                variant="outline"
                disabled={busy}
                onClick={() => void sendAction({ action: "scroll", delta_x: 0, delta_y: -480 })}
                className="h-8 w-8"
                title="Scroll up"
              >
                <ArrowUp className="h-3.5 w-3.5" />
              </Button>
              <Button
                type="button"
                size="icon"
                variant="outline"
                disabled={busy}
                onClick={() => void sendAction({ action: "scroll", delta_x: 0, delta_y: 480 })}
                className="h-8 w-8"
                title="Scroll down"
              >
                <ArrowDown className="h-3.5 w-3.5" />
              </Button>
            </div>
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
};
