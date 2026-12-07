"use client";

import React, { memo } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ActionTooltip } from "@/components/common/ActionTooltip";
import { AttachmentItems, DocChip, ImageThumb, MediaGrid } from "@/components/chat/MessageMedia";
import { downloadAttachment } from "@/lib/fileUpload";
import {
  AiImageCard,
  AiVideoCard,
  SearchSources,
  parseSearchResults,
  parseUserMessage,
  renderMessageBody,
  stripAttachmentMarkup,
} from "@/components/chat/markdown";
import { messageEditingRef } from "@/lib/messageEditGuard";
import { useI18n } from "@/i18n";
import { useSpeechPlayer } from "@/hooks/useSpeechPlayer";
import { cn } from "@/lib/utils";
import { toast } from "sonner";
import {
  AlertTriangle,
  Brain,
  ChevronLeft,
  ChevronRight,
  Cpu,
  Check,
  Clock,
  Copy,
  Globe,
  Loader2,
  Palette,
  PenLine,
  Play,
  Quote,
  RotateCw,
  Square,
  Video,
  Volume2,
  VolumeX,
  Zap,
  Sparkles,
  type LucideIcon,
} from "lucide-react";
import { getToolArgsSummary, getToolLabel, isBrowserTool } from "./toolLabels";
import { LiveBrowserCard } from "./LiveBrowserCard";
import type { BrowserFrameState, Message, ToolInvocation } from "@/types";

/** 单条消息气泡（Markdown 与富媒体渲染见 ./markdown）。 */

interface ChatMessageItemProps {
  msg: Message;
  idx: number;
  isCopied: boolean;
  onCopy: (text: string, idx: number) => void;
  onImageClick: (src: string, alt?: string) => void;
  canRegenerate?: boolean;
  regenerating?: boolean;
  onRegenerate?: (assistantMessageId: string) => void;
  onEditMessage?: (messageId: string, newText: string) => void;
  onContinue?: () => void;
  onQuote?: (quoteText: string, messageId?: string) => void;
  onSelectSuggestion?: (prompt: string) => void;
  onFileClick?: (file: { name: string; size?: number; type?: "image" | "document"; mime_type?: string; data_url?: string; text?: string }) => void;
  siblingIndex?: number;
  siblingCount?: number;
  siblingIds?: string[];
  onSwitchBranch?: (targetMessageId: string) => void;
  recentBrowserFrames?: Record<string, BrowserFrameState>;
  onOpenBrowserSession?: (frame: BrowserFrameState) => void;
}

function BranchNavigator({
  current,
  total,
  siblingIds,
  onSwitch,
}: {
  current?: number;
  total?: number;
  siblingIds?: string[];
  onSwitch?: (id: string) => void;
}) {
  const { t } = useI18n();
  if (!total || total <= 1 || !siblingIds || !onSwitch || !current) return null;

  const currentIndex = current - 1;
  const hasPrev = currentIndex > 0;
  const hasNext = currentIndex < total - 1;

  return (
    <div className="inline-flex items-center gap-0.5 rounded-lg border border-border/60 bg-surface-2/70 px-1 py-0.5 text-xs font-mono text-muted-foreground select-none">
      <button
        type="button"
        disabled={!hasPrev}
        onClick={() => hasPrev && onSwitch(siblingIds[currentIndex - 1])}
        className="flex h-5 w-5 items-center justify-center rounded-sm transition-colors hover:bg-surface-3 hover:text-foreground disabled:opacity-25 cursor-pointer disabled:cursor-not-allowed"
        aria-label={t("chat.branch.prevVersion")}
      >
        <ChevronLeft className="h-3.5 w-3.5" />
      </button>
      <span className="px-1 text-2xs font-medium tracking-tight text-foreground/80">
        {current}/{total}
      </span>
      <button
        type="button"
        disabled={!hasNext}
        onClick={() => hasNext && onSwitch(siblingIds[currentIndex + 1])}
        className="flex h-5 w-5 items-center justify-center rounded-sm transition-colors hover:bg-surface-3 hover:text-foreground disabled:opacity-25 cursor-pointer disabled:cursor-not-allowed"
        aria-label={t("chat.branch.nextVersion")}
      >
        <ChevronRight className="h-3.5 w-3.5" />
      </button>
    </div>
  );
}


function CopyButton({
  isCopied,
  onClick,
  copyLabel,
  side = "bottom",
}: {
  isCopied: boolean;
  onClick: () => void;
  copyLabel: string;
  side?: "top" | "bottom";
}) {
  const { t } = useI18n();
  return (
    <ActionTooltip label={isCopied ? t("chat.message.copiedTip") : copyLabel} side={side}>
      <Button
        type="button"
        variant="ghost"
        size="sm"
        onClick={onClick}
        className="flex h-7 items-center gap-1.5 rounded-lg px-2 text-muted-foreground transition-colors hover:bg-surface-3/80 hover:text-foreground"
      >
        {isCopied ? (
          <>
            <Check className="h-4 w-4 text-success" />
            <span className="text-xs font-medium text-success">
              {t("chat.message.copied")}
            </span>
          </>
        ) : (
          <>
            <Copy className="h-4 w-4" />
            <span className="text-xs">{t("chat.message.copy")}</span>
          </>
        )}
      </Button>
    </ActionTooltip>
  );
}

/** 朗读按钮（留在此处避免播放状态变化触发整页气泡重渲染）。 */
function SpeakButton({
  text,
  side = "bottom",
  tooltip,
}: {
  text: string;
  side?: "top" | "bottom";
  /** 省略时按「回答」处理，两侧对话各自传入更贴切的措辞。 */
  tooltip?: string;
}) {
  const { state, isBusy, error, clearError, speak, stop } = useSpeechPlayer();
  const { t } = useI18n();

  React.useEffect(() => {
    if (error) {
      toast.error(error);
      clearError();
    }
  }, [error, clearError]);

  return (
    <ActionTooltip
      label={
        isBusy
          ? t("chat.message.speakStopTip")
          : state === "error"
          ? t("chat.message.speakFailedTip")
          : tooltip ?? t("chat.message.speakAnswer")
      }
      side={side}
    >
      <Button
        type="button"
        variant="ghost"
        size="sm"
        onClick={isBusy ? stop : () => void speak(text)}
        className="flex h-7 items-center gap-1.5 rounded-lg px-2 text-muted-foreground transition-colors hover:bg-surface-3/80 hover:text-foreground"
      >
        {state === "loading" ? (
          <>
            <Loader2 className="h-4 w-4 animate-spin" />
            <span className="text-xs">{t("chat.message.speakSynthesizing")}</span>
          </>
        ) : isBusy ? (
          <>
            <VolumeX className="h-4 w-4" />
            <span className="text-xs">{t("chat.message.speakStop")}</span>
          </>
        ) : (
          <>
            <Volume2 className="h-4 w-4" />
            <span className="text-xs">{t("chat.message.speak")}</span>
          </>
        )}
      </Button>
    </ActionTooltip>
  );
}

/** 元信息里的一枚「图标 + 数值 + tooltip」徽标。 */
function MetaBadge({
  icon: Icon,
  value,
  label,
  className,
  iconClassName,
}: {
  icon: LucideIcon;
  value: string;
  label: string;
  className?: string;
  iconClassName?: string;
}) {
  return (
    <ActionTooltip label={label} side="top">
      <span className={cn("flex cursor-default items-center gap-1", className)}>
        <Icon className={cn("h-3 w-3", iconClassName)} />
        <span>{value}</span>
      </span>
    </ActionTooltip>
  );
}

export const ChatMessageItem = memo(function ChatMessageItem({
  msg,
  idx,
  isCopied,
  onCopy,
  onImageClick,
  canRegenerate,
  regenerating,
  onRegenerate,
  onEditMessage,
  onContinue,
  onQuote,
  onFileClick,
  onSelectSuggestion,
  siblingIndex,
  siblingCount,
  siblingIds,
  onSwitchBranch,
  recentBrowserFrames,
  onOpenBrowserSession,
}: ChatMessageItemProps) {
  const { t, fmt } = useI18n();
  const isUser = msg.role === "user";
  const isErrorMsg = !isUser && msg.finish_reason === "error";

  const [editing, setEditing] = React.useState(false);
  const [draft, setDraft] = React.useState("");

  const parsedUserMedia = React.useMemo(() => {
    if (msg.attachments && msg.attachments.length > 0) return null;
    return parseUserMessage(msg.content);
  }, [msg.content, msg.attachments]);

  const latestBrowserFrame = React.useMemo<BrowserFrameState | null>(() => {
    const invocations: ToolInvocation[] = msg.toolInvocations ?? [];
    if (invocations.length === 0 || !recentBrowserFrames) return null;
    for (let i = invocations.length - 1; i >= 0; i--) {
      const ti: ToolInvocation = invocations[i];
      if (
        isBrowserTool(ti.toolName) &&
        ti.result &&
        typeof ti.result === "object" &&
        "session_id" in ti.result &&
        ti.result.session_id
      ) {
        const sid = String(ti.result.session_id);
        const cached = recentBrowserFrames[sid];
        if (cached) return cached;
      }
    }
    return null;
  }, [msg.toolInvocations, recentBrowserFrames]);

  // 编辑期间告诉页面别用服务端数据覆盖 messages
  React.useEffect(() => {
    if (!editing) return;
    messageEditingRef.current = true;
    return () => {
      messageEditingRef.current = false;
    };
  }, [editing]);

  const startEdit = () => {
    setDraft(stripAttachmentMarkup(msg.content || ""));
    setEditing(true);
  };

  const commitEdit = () => {
    if (!msg.id || !onEditMessage) {
      setEditing(false);
      return;
    }
    const next = draft.trim();
    setEditing(false);
    if (!next || next === stripAttachmentMarkup(msg.content || "").trim()) return;
    onEditMessage(msg.id, next);
  };

  const searchResults = React.useMemo(
    () => (isUser ? [] : parseSearchResults(msg.search_results)),
    [isUser, msg.search_results]
  );

  const totalTokens =
    msg.token_usage || (msg.prompt_tokens || 0) + (msg.completion_tokens || 0);

  const renderUserBody = () => {
    if (editing) {
      return (
        <div className="flex w-full flex-col gap-2">
          <textarea
            autoFocus
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => {
              if (e.nativeEvent.isComposing || e.keyCode === 229) return;
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                commitEdit();
              }
              if (e.key === "Escape") setEditing(false);
            }}
            rows={3}
            aria-label={t("chat.message.editAria")}
            className="w-full resize-none bg-transparent px-1 py-0.5 text-subhead leading-relaxed text-foreground focus:outline-none"
          />
          <div className="flex items-center justify-end gap-2 pt-1">
            <Button
              type="button"
              variant="ghost"
              size="sm"
              onClick={() => setEditing(false)}
              className="h-7 rounded-lg px-2.5 text-xs font-medium"
            >
              {t("chat.message.editCancel")}
            </Button>
            <Button
              type="button"
              variant="default"
              size="sm"
              onClick={commitEdit}
              className="h-7 rounded-lg px-2.5 text-xs font-medium"
            >
              {t("chat.message.editSend")}
            </Button>
          </div>
        </div>
      );
    }

    const attachments = msg.attachments;
    if (attachments && attachments.length > 0) {
      return (
        <>
          <AttachmentItems
            attachments={attachments}
            onImageClick={onImageClick}
            onFileClick={onFileClick}
          />
          {msg.content?.trim() && (
            <div className="whitespace-pre-wrap break-words [overflow-wrap:anywhere]">{msg.content.trim()}</div>
          )}
        </>
      );
    }

    const parsed = parsedUserMedia;
    if (!parsed) return null;
    const hasMedia = parsed.images.length > 0 || parsed.docs.length > 0;

    const trimmedText = (parsed.text || "").trim();
    const fallbackText = (msg.content || "").trim();

    return (
      <>
        {hasMedia && (
          <MediaGrid>
            {parsed.images.map((img, i) => (
              <ImageThumb
                key={i}
                src={img.url}
                alt={img.name}
                onClick={() => onImageClick(img.url, img.name)}
              />
            ))}
            {parsed.docs.map((docName, i) => (
              <DocChip
                key={i}
                name={docName}
                onPreview={onFileClick ? () => onFileClick({ name: docName, type: "document" }) : undefined}
                onDownload={() => downloadAttachment({ name: docName })}
              />
            ))}
          </MediaGrid>
        )}
        {trimmedText ? (
          <div className="whitespace-pre-wrap break-words [overflow-wrap:anywhere]">{trimmedText}</div>
        ) : !hasMedia && fallbackText ? (
          <div className="whitespace-pre-wrap break-words [overflow-wrap:anywhere]">{fallbackText}</div>
        ) : null}
      </>
    );
  };

  return (
    <div className={cn("group flex w-full", isUser ? "justify-end" : "justify-start")}>
      <div
        className={cn(
          "flex min-w-0 flex-col",
          isUser
            ? editing
              ? "w-full max-w-full items-end sm:max-w-[75%]"
              : "max-w-[85%] items-end sm:max-w-[75%]"
            : "w-full max-w-full items-start"
        )}
      >
        <div
          className={cn(
            "min-w-0 max-w-full break-words [overflow-wrap:anywhere]",
            isUser
              ? editing
                ? "w-full rounded-3xl border border-primary/40 bg-surface-1 px-4 py-3 text-subhead leading-relaxed text-foreground shadow-sm ring-2 ring-primary/15 dark:bg-surface-3"
                : "rounded-3xl bg-surface-3 px-5 py-3 text-subhead leading-relaxed text-foreground shadow-2xs"
              : isErrorMsg
              ? "w-full rounded-2xl border border-destructive/30 bg-destructive/5 p-3.5 shadow-sm"
              : "w-full py-0.5 text-foreground leading-[1.75]"
          )}
        >
          {isUser ? (
            <div>{renderUserBody()}</div>
          ) : isErrorMsg ? (
            <div>
              <div className="mb-1 flex items-center gap-1.5 font-bold text-destructive">
                <AlertTriangle className="h-4 w-4 shrink-0" />
                <span>{t("chat.message.errorHeading")}</span>
              </div>
              <div className="break-words whitespace-pre-wrap rounded-lg border border-destructive/20 bg-destructive/5 p-2.5 font-mono text-xs [overflow-wrap:anywhere]">
                {msg.content}
              </div>
            </div>
          ) : (
            <>
              {searchResults.length > 0 && (
                <SearchSources results={searchResults} className="mb-2.5" />
              )}

              {msg.toolInvocations && msg.toolInvocations.length > 0 && (
                <details
                  open={false}
                  className="group mb-2.5 overflow-hidden rounded-xl border border-border/70 bg-surface-3/30 text-xs transition-all"
                >
                  <summary className="flex cursor-pointer select-none items-center justify-between p-2.5 font-medium text-foreground transition-colors hover:bg-surface-3/50">
                    <span className="flex items-center gap-1.5">
                      <Cpu className="h-3.5 w-3.5 text-primary" />
                      <span>{t("chat.message.toolCalls", { count: msg.toolInvocations.length })}</span>
                    </span>
                    <span
                      aria-hidden="true"
                      className="ml-2 shrink-0 text-xs text-muted-foreground transition-transform group-open:rotate-180"
                    >
                      ▼
                    </span>
                  </summary>
                  <div className="space-y-1.5 border-t border-border/40 p-2">
                    {msg.toolInvocations.map((tool) => {
                      const summary = getToolArgsSummary(tool);
                      return (
                        <div
                          key={tool.toolCallId}
                          className="rounded-lg border border-border/60 bg-card p-2 text-xs"
                        >
                          <div className="flex items-center justify-between gap-2 font-medium">
                            <div className="flex min-w-0 items-center gap-2">
                              {tool.state === "call" ? (
                                <RotateCw className="h-3.5 w-3.5 shrink-0 animate-spin text-primary" />
                              ) : isBrowserTool(tool.toolName) ? (
                                <Globe className="h-3.5 w-3.5 shrink-0 text-primary" />
                              ) : tool.toolName === "image_generation" ? (
                                <Palette className="h-3.5 w-3.5 shrink-0 text-primary" />
                              ) : tool.toolName === "video_generation" ? (
                                <Video className="h-3.5 w-3.5 shrink-0 text-primary" />
                              ) : (
                                <Cpu className="h-3.5 w-3.5 shrink-0 text-primary" />
                              )}
                              <span className="shrink-0 font-semibold text-foreground">
                                {getToolLabel(tool.toolName, t)}
                              </span>
                              {summary && (
                                <span className="truncate font-mono text-2xs text-muted-foreground" title={summary}>
                                  {summary}
                                </span>
                              )}
                            </div>
                            <span className="shrink-0 font-mono text-xs text-muted-foreground">
                              {tool.state === "call" ? t("chat.message.toolRunning") : t("chat.message.toolDone")}
                            </span>
                          </div>
                          {tool.state === "result" && tool.result && (
                            <div className="mt-1.5 max-h-48 overflow-y-auto rounded-md bg-surface-2/60 p-2 font-mono text-2xs leading-relaxed text-muted-foreground break-words select-text border border-border/30">
                              <pre className="whitespace-pre-wrap font-mono text-2xs">
                                {typeof tool.result === "string"
                                  ? tool.result
                                  : JSON.stringify(tool.result, null, 2)}
                              </pre>
                            </div>
                          )}
                        </div>
                      );
                    })}
                  </div>
                </details>
              )}

              {latestBrowserFrame && onOpenBrowserSession && (
                <LiveBrowserCard
                  frame={latestBrowserFrame}
                  isLive={false}
                  onOpenTakeover={onOpenBrowserSession}
                  className="mb-2.5"
                />
              )}

              {msg.generatedImages && msg.generatedImages.length > 0 && (
                <div className="mb-2 space-y-3">
                  {msg.generatedImages.map((img, imgIdx) => (
                    <AiImageCard
                      key={img.id || imgIdx}
                      image={img}
                      onImageClick={onImageClick}
                    />
                  ))}
                </div>
              )}

              {msg.generatedVideos && msg.generatedVideos.length > 0 && (
                <div className="mb-2 space-y-3">
                  {msg.generatedVideos.map((vid, vidIdx) => (
                    <AiVideoCard
                      key={vid.id || vidIdx}
                      video={vid}
                    />
                  ))}
                </div>
              )}

              {Array.isArray(msg.memory_updated) && msg.memory_updated.length > 0 && (
                <div className="mb-2.5 inline-flex items-center gap-1.5 rounded-full border border-primary/20 bg-primary/5 px-2.5 py-1 text-xs text-primary select-none">
                  <Brain className="h-3.5 w-3.5 shrink-0" />
                  <span>{t("chat.memory.badgePrefix")}{msg.memory_updated.join("；")}</span>
                </div>
              )}

              {renderMessageBody(msg.content, false, onImageClick)}

              {Array.isArray(msg.suggested_questions) && msg.suggested_questions.length > 0 && (
                <div className="mt-3.5 mb-1.5 flex flex-wrap items-center gap-1.5 w-full">
                  <div className="w-full flex items-center gap-1 text-2xs font-medium text-muted-foreground/80 mb-0.5">
                    <Sparkles className="h-3 w-3 text-primary shrink-0" />
                    <span>{t("chat.message.suggestedQuestions") || "推荐追问："}</span>
                  </div>
                  {msg.suggested_questions.map((q, qIdx) => (
                    <button
                      key={qIdx}
                      type="button"
                      onClick={() => onSelectSuggestion?.(q)}
                      className="group/chip inline-flex items-center gap-1.5 rounded-full border border-border/80 bg-surface-2/70 px-3 py-1 text-xs text-foreground/85 transition-all hover:border-primary/60 hover:bg-primary/5 hover:text-primary active:scale-[0.98] cursor-pointer"
                    >
                      <span>{q}</span>
                    </button>
                  ))}
                </div>
              )}
            </>
          )}
        </div>

        {!isUser && isErrorMsg && (
          <div className="mt-2 flex items-center gap-1.5 px-0.5 text-xs text-muted-foreground select-none">
            <CopyButton
              isCopied={isCopied}
              onClick={() => onCopy(msg.content, idx)}
              copyLabel={t("chat.message.copyAnswer")}
            />
            {onRegenerate && (
              <ActionTooltip label={t("chat.message.retryTip")} side="bottom">
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  disabled={!canRegenerate || regenerating}
                  onClick={() => msg.id && onRegenerate(msg.id)}
                  className="flex h-7 items-center gap-1.5 rounded-lg px-2 text-destructive/90 transition-colors hover:bg-destructive/10 hover:text-destructive"
                >
                  <RotateCw className="h-3.5 w-3.5" />
                  <span className="text-xs">{t("chat.message.retry")}</span>
                </Button>
              </ActionTooltip>
            )}
          </div>
        )}

        {!isUser && !isErrorMsg && (
          <div className="mt-2 flex flex-wrap items-center justify-between gap-2 px-0.5 text-xs text-muted-foreground select-none">
            <div className="flex items-center gap-1">
              <BranchNavigator
                current={siblingIndex}
                total={siblingCount}
                siblingIds={siblingIds}
                onSwitch={onSwitchBranch}
              />

              <CopyButton
                isCopied={isCopied}
                onClick={() => onCopy(msg.content, idx)}
                copyLabel={t("chat.message.copyAnswer")}
              />

              <SpeakButton text={msg.content} />

              {onQuote && (
                <ActionTooltip label={t("chat.message.quoteAnswer")} side="bottom">
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    onClick={() => onQuote(msg.content, msg.id)}
                    className="flex h-7 items-center gap-1.5 rounded-lg px-2 text-muted-foreground transition-colors hover:bg-surface-3/80 hover:text-foreground"
                  >
                    <Quote className="h-4 w-4" />
                    <span className="text-xs">{t("chat.message.quote")}</span>
                  </Button>
                </ActionTooltip>
              )}

              {msg.finish_reason === "abort" && (
                <ActionTooltip label={t("chat.message.abortedTip")} side="bottom">
                  <span className="inline-flex h-7 cursor-default items-center gap-1 rounded-lg border border-amber-500/25 bg-amber-500/10 px-2 text-xs font-medium text-amber-600 dark:text-amber-400">
                    <Square className="h-2.5 w-2.5 fill-current" />
                    <span>{t("chat.message.aborted")}</span>
                  </span>
                </ActionTooltip>
              )}

              {msg.finish_reason === "length" && (
                <>
                  <ActionTooltip label={t("chat.message.truncatedTip")} side="bottom">
                    <span className="inline-flex h-7 cursor-default items-center gap-1 rounded-lg border border-amber-500/25 bg-amber-500/10 px-2 text-xs font-medium text-amber-600 dark:text-amber-400">
                      <AlertTriangle className="h-2.5 w-2.5" />
                      <span>{t("chat.message.truncated")}</span>
                    </span>
                  </ActionTooltip>
                  {onContinue && (
                    <ActionTooltip label={t("chat.message.continueTip")} side="bottom">
                      <Button
                        type="button"
                        variant="ghost"
                        size="sm"
                        onClick={onContinue}
                        className="flex h-7 items-center gap-1 rounded-lg border border-primary/30 bg-primary/10 px-2 text-xs font-medium text-primary hover:bg-primary/20"
                      >
                        <Play className="h-4 w-4 fill-current" />
                        <span>{t("chat.message.continue")}</span>
                      </Button>
                    </ActionTooltip>
                  )}
                </>
              )}

              {canRegenerate && onRegenerate && (
                <ActionTooltip label={t("chat.message.regenerateTip")} side="bottom">
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    disabled={regenerating}
                    onClick={() => msg.id && onRegenerate(msg.id)}
                    className="flex h-7 items-center gap-1.5 rounded-lg px-2 text-muted-foreground transition-colors hover:bg-surface-3/80 hover:text-foreground disabled:opacity-50"
                  >
                    <RotateCw className={cn("h-4 w-4", regenerating && "animate-spin")} />
                    <span className="text-xs">{t("chat.message.regenerate")}</span>
                  </Button>
                </ActionTooltip>
              )}
            </div>

            <div className="flex flex-wrap items-center gap-2 font-mono text-xs opacity-75 transition-opacity hover:opacity-100 md:opacity-60">
              {msg.created_at && (
                <MetaBadge
                  icon={Clock}
                  value={fmt.dateTime(msg.created_at)}
                  label={t("chat.message.replyTime")}
                />
              )}

              {msg.model && (
                <ActionTooltip label={t("chat.message.replyModel")} side="top">
                  <Badge
                    variant="secondary"
                    className="h-5 cursor-default px-2 py-0 font-mono text-xs font-normal"
                  >
                    <Cpu className="mr-1 h-3 w-3 text-primary" />
                    <span>{msg.model}</span>
                  </Badge>
                </ActionTooltip>
              )}

              {typeof msg.thinking_duration_ms === "number" && msg.thinking_duration_ms > 0 && (
                <MetaBadge
                  icon={Clock}
                  value={t("chat.message.thinkingDuration", {
                    duration: fmt.duration(msg.thinking_duration_ms),
                  })}
                  label={t("chat.message.thinkingDurationTip")}
                  className="font-medium text-success"
                  iconClassName="text-success"
                />
              )}

              {typeof msg.duration_ms === "number" && msg.duration_ms > 0 && (
                <MetaBadge
                  icon={Zap}
                  value={fmt.duration(msg.duration_ms)}
                  label={t("chat.message.totalDuration")}
                  className="font-medium text-amber-600 dark:text-amber-400"
                  iconClassName="text-amber-500"
                />
              )}

              {totalTokens ? (
                <MetaBadge
                  icon={Cpu}
                  value={t("chat.message.tokenUsage", { count: totalTokens })}
                  label={t("chat.message.tokenUsageTip")}
                  className="text-xs text-slate-500 dark:text-slate-400"
                />
              ) : null}
            </div>
          </div>
        )}

        {isUser && !editing && (
          <div className="mt-2 flex flex-wrap items-center justify-end gap-1 px-0.5 text-xs text-muted-foreground select-none">
            <BranchNavigator
              current={siblingIndex}
              total={siblingCount}
              siblingIds={siblingIds}
              onSwitch={onSwitchBranch}
            />
            {msg.id && onEditMessage && (
              <ActionTooltip label={t("chat.message.editTip")} side="bottom">
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  onClick={startEdit}
                  className="flex h-7 items-center gap-1.5 rounded-lg px-2 text-muted-foreground transition-colors hover:bg-surface-3/80 hover:text-foreground"
                >
                  <PenLine className="h-4 w-4" />
                  <span className="text-xs">{t("chat.message.edit")}</span>
                </Button>
              </ActionTooltip>
            )}
            {onQuote && (
              <ActionTooltip label={t("chat.message.quoteQuestion")} side="bottom">
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  onClick={() => onQuote(stripAttachmentMarkup(msg.content || ""), msg.id)}
                  className="flex h-7 items-center gap-1.5 rounded-lg px-2 text-muted-foreground transition-colors hover:bg-surface-3/80 hover:text-foreground"
                >
                  <Quote className="h-4 w-4" />
                  <span className="text-xs">{t("chat.message.quote")}</span>
                </Button>
              </ActionTooltip>
            )}
            <CopyButton
              isCopied={isCopied}
              onClick={() => onCopy(stripAttachmentMarkup(msg.content || "").trim(), idx)}
              copyLabel={t("chat.message.copyQuestion")}
            />
            <SpeakButton
              text={stripAttachmentMarkup(msg.content || "")}
              tooltip={t("chat.message.speakQuestion")}
            />
          </div>
        )}
      </div>
    </div>
  );
});
