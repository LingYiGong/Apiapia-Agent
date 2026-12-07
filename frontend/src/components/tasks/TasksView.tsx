"use client";

import React, { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "@/lib/auth";
import { useI18n } from "@/i18n";
import { apiRequest } from "@/lib/api";
import { ViewShell } from "@/components/common/ViewShell";
import { ConfirmDialog } from "@/components/common/ConfirmDialog";
import { EmptyState } from "@/components/common/EmptyState";
import { Panel } from "@/components/common/Panel";
import { FullPageSkeleton } from "@/components/common/PageSkeleton";
import { useRequireAuth } from "@/hooks/useRequireAuth";
import { useRefreshOnResume } from "@/hooks/useRefreshOnResume";
import { renderMessageBody } from "@/components/chat/markdown";
import { getToolArgsSummary, getToolLabel } from "@/components/chat/toolLabels";
import type { MobileTab } from "@/config/navigation";
import type {
  NotificationItem,
  NotificationListResponse,
  NotifyTargetConfig,
  ScheduledTaskItem,
  TaskNotifyChannel,
  TaskRunItem,
  TaskScheduleType,
} from "@/types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Textarea } from "@/components/ui/textarea";
import { toast } from "sonner";
import { cn } from "@/lib/utils";
import {
  Bell,
  CalendarClock,
  Check,
  CheckCheck,
  Clock,
  Globe,
  History,
  MessageSquare,
  Pencil,
  Play,
  Plus,
  RefreshCw,
  RotateCw,
  Search,
  Sparkles,
  Trash2,
} from "lucide-react";

export interface TasksViewProps {
  isMobileSpa?: boolean;
  onSelectMobileTab?: (tab: MobileTab) => void;
  active?: boolean;
}

const WEEKDAY_OPTIONS = [
  { id: 1, label: "一" },
  { id: 2, label: "二" },
  { id: 3, label: "三" },
  { id: 4, label: "四" },
  { id: 5, label: "五" },
  { id: 6, label: "六" },
  { id: 7, label: "日" },
];

const COMMON_TIMEZONES = [
  "Asia/Shanghai",
  "Asia/Tokyo",
  "Asia/Taipei",
  "Asia/Hong_Kong",
  "Asia/Singapore",
  "America/New_York",
  "America/Los_Angeles",
  "Europe/London",
  "UTC",
];

function detectDefaultTimezone(): string {
  try {
    const tz = Intl.DateTimeFormat().resolvedOptions().timeZone;
    if (tz) return tz;
  } catch {
    // ignore
  }
  return "Asia/Shanghai";
}

function formatDateTime(iso?: string | null): string {
  if (!iso) return "—";
  try {
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return iso;
    return d.toLocaleString(undefined, {
      month: "2-digit",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
    });
  } catch {
    return iso;
  }
}

interface TaskFormState {
  name: string;
  prompt: string;
  schedule_type: TaskScheduleType;
  interval_minutes: number;
  schedule_time: string;
  schedule_weekdays: number[];
  timezone: string;
  web_search_enabled: boolean;
  browser_enabled: boolean;
  notify_on_change_only: boolean;
  notify_channels: TaskNotifyChannel[];
  notify_target: NotifyTargetConfig;
}

function defaultFormState(): TaskFormState {
  return {
    name: "",
    prompt: "",
    schedule_type: "daily",
    interval_minutes: 60,
    schedule_time: "08:00",
    schedule_weekdays: [1, 2, 3, 4, 5],
    timezone: detectDefaultTimezone(),
    web_search_enabled: true,
    browser_enabled: true,
    notify_on_change_only: false,
    notify_channels: ["in_app"],
    notify_target: {},
  };
}

export const TasksView: React.FC<TasksViewProps> = ({
  isMobileSpa = false,
  onSelectMobileTab,
  active = true,
}) => {
  const { user, loading } = useAuth();
  const router = useRouter();
  const { t } = useI18n();

  useRequireAuth();

  const [tab, setTab] = useState<"tasks" | "notifications">("tasks");
  const [tasks, setTasks] = useState<ScheduledTaskItem[]>([]);
  const [notifications, setNotifications] = useState<NotificationItem[]>([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [initialLoading, setInitialLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);

  // Form dialog state
  const [formOpen, setFormOpen] = useState(false);
  const [editingTaskId, setEditingTaskId] = useState<string | null>(null);
  const [form, setForm] = useState<TaskFormState>(defaultFormState);
  const [saving, setSaving] = useState(false);

  // Run history dialog state
  const [runsDialogTask, setRunsDialogTask] = useState<ScheduledTaskItem | null>(null);
  const [runs, setRuns] = useState<TaskRunItem[]>([]);
  const [loadingRuns, setLoadingRuns] = useState(false);

  // Delete confirm state
  const [deleteTarget, setDeleteTarget] = useState<ScheduledTaskItem | null>(null);

  const loadAll = useCallback(async (quiet = false) => {
    if (!user) return;
    if (!quiet) setRefreshing(true);
    try {
      const [taskList, notifData] = await Promise.all([
        apiRequest<ScheduledTaskItem[]>("/tasks"),
        apiRequest<NotificationListResponse>("/tasks/notifications?limit=50"),
      ]);
      setTasks(Array.isArray(taskList) ? taskList : []);
      setNotifications(Array.isArray(notifData?.items) ? notifData.items : []);
      setUnreadCount(Number(notifData?.unread_count || 0));
    } catch {
      if (!quiet) toast.error(t("tasks.toast.loadFailed"));
    } finally {
      setInitialLoading(false);
      setRefreshing(false);
    }
  }, [user, t]);

  useEffect(() => {
    if (user && active) {
      loadAll(false);
    }
  }, [user, active, loadAll]);

  useRefreshOnResume(() => {
    if (user && active) loadAll(true);
  });

  // Auto-poll every 4s while any task is currently running in the background
  const hasRunningTask = tasks.some((item) => item.status === "running");
  useEffect(() => {
    if (!user || !active || !hasRunningTask) return;
    const timer = window.setInterval(() => {
      loadAll(true);
    }, 4000);
    return () => window.clearInterval(timer);
  }, [user, active, hasRunningTask, loadAll]);

  const openCreateModal = (preset?: Partial<TaskFormState>) => {
    setEditingTaskId(null);
    setForm({ ...defaultFormState(), ...(preset || {}) });
    setFormOpen(true);
  };

  const openEditModal = (task: ScheduledTaskItem) => {
    setEditingTaskId(task.id);
    setForm({
      name: task.name,
      prompt: task.prompt,
      schedule_type: (task.schedule_type as TaskScheduleType) || "daily",
      interval_minutes: task.interval_minutes || 60,
      schedule_time: task.schedule_time || "08:00",
      schedule_weekdays: task.schedule_weekdays?.length ? task.schedule_weekdays : [1, 2, 3, 4, 5],
      timezone: task.timezone || detectDefaultTimezone(),
      web_search_enabled: task.web_search_enabled,
      browser_enabled: task.browser_enabled,
      notify_on_change_only: task.notify_on_change_only,
      notify_channels: (task.notify_channels as TaskNotifyChannel[])?.length
        ? (task.notify_channels as TaskNotifyChannel[])
        : ["in_app"],
      notify_target: { ...(task.notify_target || {}) },
    });
    setFormOpen(true);
  };

  const toggleChannel = (channel: TaskNotifyChannel) => {
    setForm((prev) => {
      const exists = prev.notify_channels.includes(channel);
      const next = exists
        ? prev.notify_channels.filter((c) => c !== channel)
        : [...prev.notify_channels, channel];
      return {
        ...prev,
        notify_channels: next.length > 0 ? next : ["in_app"],
      };
    });
  };

  const toggleWeekday = (day: number) => {
    setForm((prev) => {
      const exists = prev.schedule_weekdays.includes(day);
      const next = exists
        ? prev.schedule_weekdays.filter((d) => d !== day)
        : [...prev.schedule_weekdays, day].sort((a, b) => a - b);
      return { ...prev, schedule_weekdays: next.length ? next : [day] };
    });
  };

  const handleSaveTask = async () => {
    if (!form.name.trim() || !form.prompt.trim()) return;
    setSaving(true);
    try {
      const payload = {
        name: form.name.trim(),
        prompt: form.prompt.trim(),
        schedule_type: form.schedule_type,
        interval_minutes: Math.max(5, Number(form.interval_minutes) || 60),
        schedule_time: form.schedule_time || "08:00",
        schedule_weekdays: form.schedule_weekdays,
        timezone: form.timezone || "Asia/Shanghai",
        web_search_enabled: form.web_search_enabled,
        browser_enabled: form.browser_enabled,
        notify_on_change_only: form.notify_on_change_only,
        notify_channels: form.notify_channels,
        notify_target: form.notify_target,
      };
      if (editingTaskId) {
        await apiRequest(`/tasks/${editingTaskId}`, {
          method: "PATCH",
          body: JSON.stringify(payload),
        });
        toast.success(t("tasks.toast.updated"));
      } else {
        await apiRequest("/tasks", {
          method: "POST",
          body: JSON.stringify(payload),
        });
        toast.success(t("tasks.toast.created"));
      }
      setFormOpen(false);
      await loadAll(true);
    } catch {
      toast.error(t("tasks.toast.actionFailed"));
    } finally {
      setSaving(false);
    }
  };

  const handleToggleEnabled = async (task: ScheduledTaskItem, nextEnabled: boolean) => {
    try {
      const updated = await apiRequest<ScheduledTaskItem>(`/tasks/${task.id}`, {
        method: "PATCH",
        body: JSON.stringify({ enabled: nextEnabled }),
      });
      setTasks((prev) => prev.map((item) => (item.id === task.id ? updated : item)));
    } catch {
      toast.error(t("tasks.toast.actionFailed"));
    }
  };

  const handleRunNow = async (task: ScheduledTaskItem) => {
    try {
      const res = await apiRequest<{ ok: boolean; already_running?: boolean }>(`/tasks/${task.id}/run`, {
        method: "POST",
      });
      if (res.already_running) {
        toast.info(t("tasks.toast.alreadyRunning"));
        return;
      }
      toast.success(t("tasks.toast.triggered"));
      setTasks((prev) =>
        prev.map((item) => (item.id === task.id ? { ...item, status: "running" } : item))
      );
    } catch {
      toast.error(t("tasks.toast.actionFailed"));
    }
  };

  const handleDeleteTask = async () => {
    if (!deleteTarget) return;
    try {
      await apiRequest(`/tasks/${deleteTarget.id}`, { method: "DELETE" });
      setTasks((prev) => prev.filter((item) => item.id !== deleteTarget.id));
      toast.success(t("tasks.toast.deleted"));
    } catch {
      toast.error(t("tasks.toast.actionFailed"));
    } finally {
      setDeleteTarget(null);
    }
  };

  const openRunsModal = async (task: ScheduledTaskItem) => {
    setRunsDialogTask(task);
    setRuns([]);
    setLoadingRuns(true);
    try {
      const list = await apiRequest<TaskRunItem[]>(`/tasks/${task.id}/runs?limit=20`);
      setRuns(Array.isArray(list) ? list : []);
    } catch {
      toast.error(t("tasks.toast.loadFailed"));
    } finally {
      setLoadingRuns(false);
    }
  };

  const handleMarkRead = async (notif: NotificationItem) => {
    if (notif.is_read) return;
    try {
      await apiRequest(`/tasks/notifications/${notif.id}/read`, { method: "POST" });
      setNotifications((prev) =>
        prev.map((item) => (item.id === notif.id ? { ...item, is_read: true } : item))
      );
      setUnreadCount((c) => Math.max(0, c - 1));
    } catch {
      toast.error(t("tasks.toast.actionFailed"));
    }
  };

  const handleMarkAllRead = async () => {
    try {
      await apiRequest("/tasks/notifications/read-all", { method: "POST" });
      setNotifications((prev) => prev.map((item) => ({ ...item, is_read: true })));
      setUnreadCount(0);
      toast.success(t("tasks.toast.markedAllRead"));
    } catch {
      toast.error(t("tasks.toast.actionFailed"));
    }
  };

  const handleDeleteNotification = async (notifId: string) => {
    try {
      await apiRequest(`/tasks/notifications/${notifId}`, { method: "DELETE" });
      setNotifications((prev) => {
        const target = prev.find((n) => n.id === notifId);
        if (target && !target.is_read) {
          setUnreadCount((c) => Math.max(0, c - 1));
        }
        return prev.filter((n) => n.id !== notifId);
      });
    } catch {
      toast.error(t("tasks.toast.actionFailed"));
    }
  };

  const renderScheduleLabel = (task: ScheduledTaskItem): string => {
    if (task.schedule_type === "interval") {
      return t("tasks.schedule.interval", { minutes: task.interval_minutes || 60 });
    }
    if (task.schedule_type === "weekly") {
      const days = (task.schedule_weekdays || []).join(",");
      return t("tasks.schedule.weekly", { days, time: task.schedule_time || "08:00" });
    }
    if (task.schedule_type === "once") {
      return t("tasks.schedule.once");
    }
    return t("tasks.schedule.daily", { time: task.schedule_time || "08:00" });
  };

  const renderStatusBadge = (task: ScheduledTaskItem) => {
    if (task.status === "running") {
      return (
        <Badge variant="default" className="gap-1 bg-primary/15 text-primary hover:bg-primary/20">
          <RotateCw className="h-3 w-3 animate-spin" />
          {t("tasks.status.running")}
        </Badge>
      );
    }
    if (!task.enabled || task.status === "paused") {
      return <Badge variant="secondary">{t("tasks.status.paused")}</Badge>;
    }
    if (task.status === "error") {
      return <Badge variant="destructive">{t("tasks.status.error")}</Badge>;
    }
    if (task.status === "completed") {
      return <Badge variant="outline">{t("tasks.status.completed")}</Badge>;
    }
    return (
      <Badge variant="outline" className="border-emerald-500/40 text-emerald-600 dark:text-emerald-400">
        {t("tasks.status.idle")}
      </Badge>
    );
  };

  if (loading || initialLoading) {
    return <FullPageSkeleton variant="list" />;
  }
  if (!user) return null;

  return (
    <ViewShell
      title={t("tasks.title")}
      isMobileSpa={isMobileSpa}
      onSelectMobileTab={onSelectMobileTab}
      maxWidth="6xl"
      headerRight={
        <Button size="sm" onClick={() => openCreateModal()} className="gap-1.5">
          <Plus className="h-4 w-4" />
          <span>{t("tasks.actions.create")}</span>
        </Button>
      }
    >
      <div className="space-y-6 py-4 sm:py-6">
        {/* Top header */}
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h1 className="flex items-center gap-2 text-xl font-bold tracking-tight sm:text-2xl">
              <CalendarClock className="h-6 w-6 text-primary" />
              <span>{t("tasks.title")}</span>
            </h1>
            <p className="mt-1 text-sm text-muted-foreground">{t("tasks.subtitle")}</p>
          </div>
          <div className="flex items-center gap-2">
            <Button
              variant="outline"
              size="sm"
              onClick={() => loadAll(false)}
              disabled={refreshing}
              className="gap-1.5"
            >
              <RefreshCw className={cn("h-3.5 w-3.5", refreshing && "animate-spin")} />
              <span>{t("tasks.actions.refresh")}</span>
            </Button>
            <Button size="sm" onClick={() => openCreateModal()} className="gap-1.5">
              <Plus className="h-4 w-4" />
              <span>{t("tasks.actions.create")}</span>
            </Button>
          </div>
        </div>

        {/* Quick presets */}
        <Panel className="p-3.5 sm:p-4">
          <div className="mb-2.5 flex items-center gap-1.5 text-xs font-medium text-muted-foreground">
            <Sparkles className="h-3.5 w-3.5 text-primary" />
            <span>{t("tasks.presets.heading")}</span>
          </div>
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
            <button
              type="button"
              onClick={() =>
                openCreateModal({
                  name: t("tasks.presets.githubTitle"),
                  prompt: t("tasks.presets.githubPrompt"),
                  schedule_type: "daily",
                  schedule_time: "08:30",
                  browser_enabled: true,
                  web_search_enabled: true,
                })
              }
              className="rounded-lg border border-border/70 bg-card/60 p-3 text-left transition-colors hover:border-primary/40 hover:bg-accent/40"
            >
              <div className="text-sm font-medium text-foreground">{t("tasks.presets.githubTitle")}</div>
              <div className="mt-1 line-clamp-2 text-xs text-muted-foreground">
                {t("tasks.presets.githubPrompt")}
              </div>
            </button>
            <button
              type="button"
              onClick={() =>
                openCreateModal({
                  name: t("tasks.presets.monitorTitle"),
                  prompt: t("tasks.presets.monitorPrompt"),
                  schedule_type: "interval",
                  interval_minutes: 120,
                  browser_enabled: true,
                  web_search_enabled: false,
                  notify_on_change_only: true,
                })
              }
              className="rounded-lg border border-border/70 bg-card/60 p-3 text-left transition-colors hover:border-primary/40 hover:bg-accent/40"
            >
              <div className="text-sm font-medium text-foreground">{t("tasks.presets.monitorTitle")}</div>
              <div className="mt-1 line-clamp-2 text-xs text-muted-foreground">
                {t("tasks.presets.monitorPrompt")}
              </div>
            </button>
            <button
              type="button"
              onClick={() =>
                openCreateModal({
                  name: t("tasks.presets.newsTitle"),
                  prompt: t("tasks.presets.newsPrompt"),
                  schedule_type: "daily",
                  schedule_time: "08:00",
                  browser_enabled: true,
                  web_search_enabled: true,
                })
              }
              className="rounded-lg border border-border/70 bg-card/60 p-3 text-left transition-colors hover:border-primary/40 hover:bg-accent/40"
            >
              <div className="text-sm font-medium text-foreground">{t("tasks.presets.newsTitle")}</div>
              <div className="mt-1 line-clamp-2 text-xs text-muted-foreground">
                {t("tasks.presets.newsPrompt")}
              </div>
            </button>
          </div>
        </Panel>

        <Tabs value={tab} onValueChange={(v) => setTab(v as "tasks" | "notifications")}>
          <TabsList>
            <TabsTrigger value="tasks" className="gap-1.5">
              <CalendarClock className="h-4 w-4" />
              <span>{t("tasks.tabs.tasks")}</span>
              <Badge variant="secondary" className="ml-1 h-5 px-1.5 text-2xs">
                {tasks.length}
              </Badge>
            </TabsTrigger>
            <TabsTrigger value="notifications" className="gap-1.5">
              <Bell className="h-4 w-4" />
              <span>{t("tasks.tabs.notifications")}</span>
              {unreadCount > 0 && (
                <Badge variant="destructive" className="ml-1 h-5 px-1.5 text-2xs">
                  {unreadCount}
                </Badge>
              )}
            </TabsTrigger>
          </TabsList>

          {/* Tab 1: Scheduled Tasks */}
          <TabsContent value="tasks" className="mt-4 space-y-3">
            {tasks.length === 0 ? (
              <EmptyState
                icon={CalendarClock}
                title={t("tasks.empty.title")}
                description={t("tasks.empty.desc")}
              />
            ) : (
              tasks.map((task) => (
                <Panel key={task.id} className="p-4 transition-colors hover:border-primary/30">
                  <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                    <div className="min-w-0 flex-1 space-y-2">
                      <div className="flex flex-wrap items-center gap-2">
                        <h3 className="text-base font-semibold text-foreground">{task.name}</h3>
                        {renderStatusBadge(task)}
                        <Badge variant="outline" className="gap-1 font-normal">
                          <Clock className="h-3 w-3" />
                          {renderScheduleLabel(task)}
                        </Badge>
                        {task.browser_enabled && (
                          <Badge variant="secondary" className="gap-1 font-normal">
                            <Globe className="h-3 w-3" />
                            Browser
                          </Badge>
                        )}
                        {task.web_search_enabled && (
                          <Badge variant="secondary" className="gap-1 font-normal">
                            <Search className="h-3 w-3" />
                            Search
                          </Badge>
                        )}
                        {task.notify_on_change_only && (
                          <Badge variant="secondary" className="font-normal">
                            {t("tasks.schedule.changeOnly")}
                          </Badge>
                        )}
                      </div>

                      <p className="text-sm text-muted-foreground whitespace-pre-wrap break-words">
                        {task.prompt}
                      </p>

                      <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted-foreground">
                        <span>{t("tasks.schedule.nextRun", { time: formatDateTime(task.next_run_at) })}</span>
                        <span>{t("tasks.schedule.lastRun", { time: formatDateTime(task.last_run_at) })}</span>
                        <span>{t("tasks.schedule.runCount", { count: task.run_count })}</span>
                        <span className="flex items-center gap-1">
                          <Bell className="h-3 w-3" />
                          {(task.notify_channels || ["in_app"]).join(", ")}
                        </span>
                      </div>

                      {task.last_result_preview && (
                        <div className="rounded-lg border border-border/60 bg-surface-2/50 p-2.5 text-xs text-muted-foreground line-clamp-3">
                          {task.last_result_preview}
                        </div>
                      )}
                    </div>

                    <div className="flex shrink-0 flex-wrap items-center gap-2 sm:flex-col sm:items-end">
                      <div className="flex items-center gap-2">
                        <Switch
                          checked={task.enabled}
                          onCheckedChange={(checked) => handleToggleEnabled(task, checked)}
                        />
                        <Button
                          size="sm"
                          variant="secondary"
                          disabled={task.status === "running"}
                          onClick={() => handleRunNow(task)}
                          className="gap-1.5"
                        >
                          {task.status === "running" ? (
                            <RotateCw className="h-3.5 w-3.5 animate-spin" />
                          ) : (
                            <Play className="h-3.5 w-3.5" />
                          )}
                          <span>
                            {task.status === "running"
                              ? t("tasks.actions.running")
                              : t("tasks.actions.runNow")}
                          </span>
                        </Button>
                      </div>

                      <div className="flex items-center gap-1">
                        <Button
                          size="sm"
                          variant="ghost"
                          onClick={() => openRunsModal(task)}
                          className="h-8 gap-1 px-2 text-xs"
                        >
                          <History className="h-3.5 w-3.5" />
                          <span>{t("tasks.actions.runs")}</span>
                        </Button>
                        {task.conversation_id && (
                          <Button
                            size="sm"
                            variant="ghost"
                            onClick={() => router.push(`/chat/${task.conversation_id}`)}
                            className="h-8 gap-1 px-2 text-xs"
                          >
                            <MessageSquare className="h-3.5 w-3.5" />
                            <span>{t("tasks.actions.openChat")}</span>
                          </Button>
                        )}
                        <Button
                          size="icon"
                          variant="ghost"
                          className="h-8 w-8"
                          onClick={() => openEditModal(task)}
                          title={t("tasks.actions.edit")}
                        >
                          <Pencil className="h-3.5 w-3.5" />
                        </Button>
                        <Button
                          size="icon"
                          variant="ghost"
                          className="h-8 w-8 text-destructive hover:text-destructive"
                          onClick={() => setDeleteTarget(task)}
                          title={t("tasks.actions.delete")}
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </Button>
                      </div>
                    </div>
                  </div>
                </Panel>
              ))
            )}
          </TabsContent>

          {/* Tab 2: Proactive Notifications */}
          <TabsContent value="notifications" className="mt-4 space-y-3">
            {notifications.length > 0 && unreadCount > 0 && (
              <div className="flex justify-end">
                <Button size="sm" variant="outline" onClick={handleMarkAllRead} className="gap-1.5">
                  <CheckCheck className="h-4 w-4" />
                  <span>{t("tasks.actions.markAllRead")}</span>
                </Button>
              </div>
            )}

            {notifications.length === 0 ? (
              <EmptyState
                icon={Bell}
                title={t("tasks.notifications.emptyTitle")}
                description={t("tasks.notifications.emptyDesc")}
              />
            ) : (
              notifications.map((notif) => (
                <Panel
                  key={notif.id}
                  className={cn(
                    "p-4 transition-colors",
                    !notif.is_read && "border-primary/40 bg-primary/5"
                  )}
                >
                  <div className="flex items-start justify-between gap-3">
                    <div className="min-w-0 flex-1 space-y-1.5">
                      <div className="flex flex-wrap items-center gap-2">
                        {!notif.is_read && (
                          <span className="h-2 w-2 rounded-full bg-primary" />
                        )}
                        <h4 className="text-sm font-semibold text-foreground">{notif.title}</h4>
                        <span className="text-xs text-muted-foreground">
                          {formatDateTime(notif.created_at)}
                        </span>
                      </div>
                      <div className="prose prose-sm dark:prose-invert max-w-none text-xs leading-relaxed">
                        {renderMessageBody(notif.body, false)}
                      </div>
                    </div>
                    <div className="flex shrink-0 items-center gap-1">
                      {!notif.is_read && (
                        <Button
                          size="sm"
                          variant="ghost"
                          onClick={() => handleMarkRead(notif)}
                          className="h-8 gap-1 px-2 text-xs"
                        >
                          <Check className="h-3.5 w-3.5" />
                          <span>{t("tasks.actions.markRead")}</span>
                        </Button>
                      )}
                      <Button
                        size="icon"
                        variant="ghost"
                        className="h-8 w-8 text-muted-foreground hover:text-destructive"
                        onClick={() => handleDeleteNotification(notif.id)}
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </Button>
                    </div>
                  </div>
                </Panel>
              ))
            )}
          </TabsContent>
        </Tabs>
      </div>

      {/* Create / Edit Task Dialog */}
      <Dialog open={formOpen} onOpenChange={setFormOpen}>
        <DialogContent className="max-h-[90vh] max-w-xl overflow-y-auto">
          <DialogHeader>
            <DialogTitle>
              {editingTaskId ? t("tasks.form.editTitle") : t("tasks.form.createTitle")}
            </DialogTitle>
          </DialogHeader>

          <div className="space-y-4 py-2">
            <div className="space-y-1.5">
              <Label>{t("tasks.form.nameLabel")}</Label>
              <Input
                value={form.name}
                onChange={(e) => setForm((p) => ({ ...p, name: e.target.value }))}
                placeholder={t("tasks.form.namePlaceholder")}
              />
            </div>

            <div className="space-y-1.5">
              <Label>{t("tasks.form.promptLabel")}</Label>
              <Textarea
                rows={4}
                value={form.prompt}
                onChange={(e) => setForm((p) => ({ ...p, prompt: e.target.value }))}
                placeholder={t("tasks.form.promptPlaceholder")}
              />
            </div>

            {/* Schedule type */}
            <div className="space-y-2">
              <Label>{t("tasks.form.scheduleTypeLabel")}</Label>
              <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                {(
                  [
                    ["daily", t("tasks.form.typeDaily")],
                    ["interval", t("tasks.form.typeInterval")],
                    ["weekly", t("tasks.form.typeWeekly")],
                    ["once", t("tasks.form.typeOnce")],
                  ] as const
                ).map(([key, label]) => (
                  <button
                    key={key}
                    type="button"
                    onClick={() => setForm((p) => ({ ...p, schedule_type: key }))}
                    className={cn(
                      "rounded-lg border px-3 py-2 text-xs font-medium transition-colors",
                      form.schedule_type === key
                        ? "border-primary bg-primary/10 text-primary"
                        : "border-border bg-card text-muted-foreground hover:bg-accent"
                    )}
                  >
                    {label}
                  </button>
                ))}
              </div>
            </div>

            {/* Dynamic schedule inputs */}
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              {(form.schedule_type === "daily" || form.schedule_type === "weekly") && (
                <div className="space-y-1.5">
                  <Label>{t("tasks.form.timeLabel")}</Label>
                  <Input
                    type="time"
                    value={form.schedule_time}
                    onChange={(e) => setForm((p) => ({ ...p, schedule_time: e.target.value }))}
                  />
                </div>
              )}

              {form.schedule_type === "interval" && (
                <div className="space-y-1.5">
                  <Label>{t("tasks.form.intervalLabel")}</Label>
                  <Input
                    type="number"
                    min={5}
                    max={43200}
                    value={form.interval_minutes}
                    onChange={(e) =>
                      setForm((p) => ({ ...p, interval_minutes: Number(e.target.value) || 60 }))
                    }
                  />
                </div>
              )}

              <div className="space-y-1.5">
                <Label>{t("tasks.form.timezoneLabel")}</Label>
                <select
                  value={form.timezone}
                  onChange={(e) => setForm((p) => ({ ...p, timezone: e.target.value }))}
                  className="flex h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm ring-offset-background focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                >
                  {Array.from(new Set([form.timezone, ...COMMON_TIMEZONES])).map((tz) => (
                    <option key={tz} value={tz}>
                      {tz}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            {form.schedule_type === "weekly" && (
              <div className="space-y-1.5">
                <Label>{t("tasks.form.weekdaysLabel")}</Label>
                <div className="flex flex-wrap gap-1.5">
                  {WEEKDAY_OPTIONS.map((w) => {
                    const selected = form.schedule_weekdays.includes(w.id);
                    return (
                      <button
                        key={w.id}
                        type="button"
                        onClick={() => toggleWeekday(w.id)}
                        className={cn(
                          "h-8 w-8 rounded-full border text-xs font-medium transition-colors",
                          selected
                            ? "border-primary bg-primary text-primary-foreground"
                            : "border-border bg-card text-muted-foreground hover:bg-accent"
                        )}
                      >
                        {w.label}
                      </button>
                    );
                  })}
                </div>
              </div>
            )}

            {/* Capabilities */}
            <div className="space-y-2 rounded-lg border border-border/70 p-3">
              <div className="text-xs font-medium text-muted-foreground">
                {t("tasks.form.capabilitiesLabel")}
              </div>
              <div className="flex items-center justify-between gap-2">
                <span className="text-sm">{t("tasks.form.browserLabel")}</span>
                <Switch
                  checked={form.browser_enabled}
                  onCheckedChange={(v) => setForm((p) => ({ ...p, browser_enabled: v }))}
                />
              </div>
              <div className="flex items-center justify-between gap-2">
                <span className="text-sm">{t("tasks.form.searchLabel")}</span>
                <Switch
                  checked={form.web_search_enabled}
                  onCheckedChange={(v) => setForm((p) => ({ ...p, web_search_enabled: v }))}
                />
              </div>
              <div className="flex items-center justify-between gap-2">
                <span className="text-sm">{t("tasks.form.changeOnlyLabel")}</span>
                <Switch
                  checked={form.notify_on_change_only}
                  onCheckedChange={(v) => setForm((p) => ({ ...p, notify_on_change_only: v }))}
                />
              </div>
            </div>

            {/* Notification Channels */}
            <div className="space-y-2.5 rounded-lg border border-border/70 p-3">
              <div className="text-xs font-medium text-muted-foreground">
                {t("tasks.form.notifyLabel")}
              </div>
              <div className="flex flex-wrap gap-2">
                {(
                  [
                    ["in_app", t("tasks.form.channelInApp")],
                    ["email", t("tasks.form.channelEmail")],
                    ["webhook", t("tasks.form.channelWebhook")],
                    ["telegram", t("tasks.form.channelTelegram")],
                    ["bark", t("tasks.form.channelBark")],
                  ] as const
                ).map(([ch, label]) => {
                  const selected = form.notify_channels.includes(ch);
                  return (
                    <button
                      key={ch}
                      type="button"
                      onClick={() => toggleChannel(ch)}
                      className={cn(
                        "rounded-full border px-3 py-1 text-xs font-medium transition-colors",
                        selected
                          ? "border-primary bg-primary/10 text-primary"
                          : "border-border bg-card text-muted-foreground hover:bg-accent"
                      )}
                    >
                      {label}
                    </button>
                  );
                })}
              </div>

              {form.notify_channels.includes("email") && (
                <Input
                  type="email"
                  value={form.notify_target.email || ""}
                  onChange={(e) =>
                    setForm((p) => ({
                      ...p,
                      notify_target: { ...p.notify_target, email: e.target.value },
                    }))
                  }
                  placeholder={t("tasks.form.emailPlaceholder")}
                />
              )}

              {form.notify_channels.includes("webhook") && (
                <Input
                  value={form.notify_target.webhook_url || ""}
                  onChange={(e) =>
                    setForm((p) => ({
                      ...p,
                      notify_target: { ...p.notify_target, webhook_url: e.target.value },
                    }))
                  }
                  placeholder={t("tasks.form.webhookPlaceholder")}
                />
              )}

              {form.notify_channels.includes("telegram") && (
                <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                  <Input
                    value={form.notify_target.telegram_bot_token || ""}
                    onChange={(e) =>
                      setForm((p) => ({
                        ...p,
                        notify_target: { ...p.notify_target, telegram_bot_token: e.target.value },
                      }))
                    }
                    placeholder={t("tasks.form.telegramTokenPlaceholder")}
                  />
                  <Input
                    value={form.notify_target.telegram_chat_id || ""}
                    onChange={(e) =>
                      setForm((p) => ({
                        ...p,
                        notify_target: { ...p.notify_target, telegram_chat_id: e.target.value },
                      }))
                    }
                    placeholder={t("tasks.form.telegramChatPlaceholder")}
                  />
                </div>
              )}

              {form.notify_channels.includes("bark") && (
                <Input
                  value={form.notify_target.bark_url || ""}
                  onChange={(e) =>
                    setForm((p) => ({
                      ...p,
                      notify_target: { ...p.notify_target, bark_url: e.target.value },
                    }))
                  }
                  placeholder={t("tasks.form.barkPlaceholder")}
                />
              )}
            </div>
          </div>

          <DialogFooter>
            <Button variant="outline" onClick={() => setFormOpen(false)}>
              {t("tasks.actions.cancel")}
            </Button>
            <Button
              onClick={handleSaveTask}
              disabled={saving || !form.name.trim() || !form.prompt.trim()}
            >
              {saving ? t("tasks.actions.saving") : t("tasks.actions.save")}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* Run History Dialog */}
      <Dialog open={!!runsDialogTask} onOpenChange={(open) => !open && setRunsDialogTask(null)}>
        <DialogContent className="max-h-[85vh] max-w-2xl overflow-y-auto">
          <DialogHeader>
            <DialogTitle>
              {t("tasks.runs.title", { name: runsDialogTask?.name || "" })}
            </DialogTitle>
          </DialogHeader>

          {loadingRuns ? (
            <div className="flex items-center justify-center py-10 text-sm text-muted-foreground">
              <RotateCw className="mr-2 h-4 w-4 animate-spin" />
              Loading…
            </div>
          ) : runs.length === 0 ? (
            <div className="py-8 text-center text-sm text-muted-foreground">
              {t("tasks.runs.empty")}
            </div>
          ) : (
            <div className="space-y-4">
              {runs.map((run) => (
                <div key={run.id} className="rounded-xl border border-border/70 bg-card p-3.5 space-y-2.5">
                  <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                    <div className="flex flex-wrap items-center gap-2">
                      <Badge
                        variant={
                          run.status === "success"
                            ? "outline"
                            : run.status === "error"
                            ? "destructive"
                            : "secondary"
                        }
                      >
                        {run.status === "success"
                          ? t("tasks.runs.success")
                          : run.status === "error"
                          ? t("tasks.runs.error")
                          : t("tasks.runs.running")}
                      </Badge>
                      <span className="text-muted-foreground">
                        {run.trigger === "manual"
                          ? t("tasks.runs.triggerManual")
                          : run.trigger === "chat"
                          ? t("tasks.runs.triggerChat")
                          : t("tasks.runs.triggerSchedule")}
                      </span>
                      <span className="font-mono text-muted-foreground">
                        {formatDateTime(run.started_at)}
                      </span>
                    </div>
                    <div className="flex items-center gap-2 font-mono text-2xs text-muted-foreground">
                      <span>{(run.duration_ms / 1000).toFixed(1)}s</span>
                      {run.total_tokens > 0 && <span>· {run.total_tokens} tok</span>}
                    </div>
                  </div>

                  {run.tool_invocations && run.tool_invocations.length > 0 && (
                    <details className="rounded-lg border border-border/50 bg-surface-2/40 p-2 text-xs">
                      <summary className="cursor-pointer font-medium text-muted-foreground">
                        {t("tasks.runs.steps", { count: run.tool_invocations.length })}
                      </summary>
                      <div className="mt-2 space-y-1">
                        {run.tool_invocations.map((step) => (
                          <div key={step.toolCallId} className="flex items-center gap-2 text-2xs">
                            <span className="font-medium text-foreground">
                              {getToolLabel(step.toolName, t)}
                            </span>
                            <span className="truncate font-mono text-muted-foreground">
                              {getToolArgsSummary(step)}
                            </span>
                          </div>
                        ))}
                      </div>
                    </details>
                  )}

                  {run.error_message && (
                    <div className="rounded-lg border border-destructive/30 bg-destructive/5 p-2.5 text-xs text-destructive">
                      {run.error_message}
                    </div>
                  )}

                  {run.output_text && (
                    <div className="prose prose-sm dark:prose-invert max-w-none text-xs leading-relaxed">
                      {renderMessageBody(run.output_text, false)}
                    </div>
                  )}

                  {run.notified_channels && run.notified_channels.length > 0 && (
                    <div className="text-2xs text-muted-foreground">
                      {t("tasks.runs.notified", { channels: run.notified_channels.join(", ") })}
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </DialogContent>
      </Dialog>

      {/* Delete Confirm Dialog */}
      <ConfirmDialog
        open={!!deleteTarget}
        onOpenChange={(open) => !open && setDeleteTarget(null)}
        title={t("tasks.confirmDelete.title")}
        description={t("tasks.confirmDelete.description", { name: deleteTarget?.name || "" })}
        danger
        onConfirm={handleDeleteTask}
      />
    </ViewShell>
  );
};
