export default {
  action: {
    confirm: "确认",
    cancel: "取消",
    save: "保存",
    close: "关闭",
    retry: "重试",
    processing: "处理中…",
  },

  time: {
    justNow: "刚刚",
    minutesAgo_one: "{n} 分钟前",
    minutesAgo_other: "{n} 分钟前",
    hoursAgo_one: "{n} 小时前",
    hoursAgo_other: "{n} 小时前",
    daysAgo_one: "{n} 天前",
    daysAgo_other: "{n} 天前",
    monthDay: "{month} 月 {day} 日",
  },

  timeGroups: {
    last24h: "最近 24 小时",
    last3d: "最近 3 天",
    last7d: "最近 7 天",
    earlier: "更早",
    pinnedConversations: "置顶对话",
    pinnedMemories: "置顶记忆",
  },

  error: {
    operationFailed: "操作失败",
    copyFailed: "复制失败，请手动复制",
  },

  a11y: {
    mobileTabBar: "移动端底部标签栏",
  },

  account: {
    menu: "{username} 的账户菜单",
    adminReady: "超级管理员权限已就绪",
    standardUser: "已登录标准用户",
    adminBadge: "管理员",
    standardBadge: "标准",
    logout: "退出登录",
  },

  speech: {
    transcribeEmpty: "录音内容为空",
    transcribeTooLarge: "音频文件约 {size}MB，超过 {max}MB 上限",
    transcribeFailed: "语音识别失败",
    speakEmptyText: "待朗读的文本为空",
    speakTextTooLong: "待朗读文本 {count} 字，超过单次 {max} 字上限",
    speakFailed: "语音合成失败",
  },
  theme: {
    label: "主题",
    system: "系统",
    light: "浅色",
    dark: "深色",
  },

  language: {
    label: "界面语言",
    description: "选择界面显示语言。AI 的回复语言会跟随此项。",
  },

  modelSync: {
    emptyTitle: "{scope}同步后列表为空",
    emptyDescription:
      "未获取到任何模型，请检查后台 .env 中的服务凭证是否有效。",
    foundNew: "发现 {count} 个新{scope}",
    updatedDescription: "{scope}列表已更新，可在选择器中查看",
    upToDate: "{scope}列表已是最新，未发现新增",
    scope: {
      language: "语言模型",
      image: "绘图模型",
      video: "视频模型",
      speech: "语音模型",
    },
  },
} as const;