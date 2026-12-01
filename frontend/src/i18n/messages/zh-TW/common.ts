export default {
  action: {
    confirm: "確認",
    cancel: "取消",
    save: "儲存",
    close: "關閉",
    retry: "重試",
    processing: "處理中…",
  },

  time: {
    justNow: "剛剛",
    minutesAgo_one: "{n} 分鐘前",
    minutesAgo_other: "{n} 分鐘前",
    hoursAgo_one: "{n} 小時前",
    hoursAgo_other: "{n} 小時前",
    daysAgo_one: "{n} 天前",
    daysAgo_other: "{n} 天前",
    monthDay: "{month} 月 {day} 日",
  },

  timeGroups: {
    last24h: "最近 24 小時",
    last3d: "最近 3 天",
    last7d: "最近 7 天",
    earlier: "更早",
    pinnedConversations: "置頂對話",
    pinnedMemories: "置頂記憶",
  },

  error: {
    operationFailed: "操作失敗",
    copyFailed: "複製失敗，請手動複製",
  },

  a11y: {
    mobileTabBar: "行動裝置底部標籤列",
  },

  account: {
    menu: "{username} 的帳戶選單",
    adminReady: "超級管理員權限已就緒",
    standardUser: "已登入標準使用者",
    adminBadge: "管理員",
    standardBadge: "標準",
    logout: "登出",
  },

  speech: {
    transcribeEmpty: "錄音內容為空",
    transcribeTooLarge: "音訊檔案約 {size}MB，超過 {max}MB 上限",
    transcribeFailed: "語音辨識失敗",
    speakEmptyText: "待朗讀的文字為空",
    speakTextTooLong: "待朗讀文字 {count} 字，超過單次 {max} 字上限",
    speakFailed: "語音合成失敗",
  },
  theme: {
    label: "主題",
    system: "系統",
    light: "淺色",
    dark: "深色",
  },

  language: {
    label: "介面語言",
    description: "選擇介面顯示語言。AI 的回覆語言也會跟隨此設定。",
  },

  modelSync: {
    emptyTitle: "{scope}同步後清單為空",
    emptyDescription: "未取得任何模型，請檢查後端 .env 中的服務憑證是否有效。",
    foundNew: "發現 {count} 個新的{scope}",
    updatedDescription: "{scope}清單已更新，可在選擇器中檢視",
    upToDate: "{scope}清單已是最新，沒有新增項目",
    scope: {
      language: "語言模型",
      image: "繪圖模型",
      video: "影片模型",
      speech: "語音模型",
    },
  },
} as const;