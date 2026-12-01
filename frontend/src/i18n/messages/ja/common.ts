export default {
  action: {
    confirm: "確認",
    cancel: "キャンセル",
    save: "保存",
    close: "閉じる",
    retry: "再試行",
    processing: "処理中…",
  },

  time: {
    justNow: "たった今",
    minutesAgo_one: "{n} 分前",
    minutesAgo_other: "{n} 分前",
    hoursAgo_one: "{n} 時間前",
    hoursAgo_other: "{n} 時間前",
    daysAgo_one: "{n} 日前",
    daysAgo_other: "{n} 日前",
    monthDay: "{month} 月 {day} 日",
  },

  timeGroups: {
    last24h: "過去 24 時間",
    last3d: "過去 3 日",
    last7d: "過去 7 日",
    earlier: "それ以前",
    pinnedConversations: "ピン留め",
    pinnedMemories: "ピン留め",
  },

  error: {
    operationFailed: "操作に失敗しました",
    copyFailed: "コピーに失敗しました。手動でコピーしてください",
  },

  a11y: {
    mobileTabBar: "モバイルの下部タブバー",
  },

  account: {
    menu: "{username} のアカウントメニュー",
    adminReady: "スーパー管理者権限が有効",
    standardUser: "一般ユーザーとしてログイン中",
    adminBadge: "管理者",
    standardBadge: "一般",
    logout: "ログアウト",
  },

  speech: {
    transcribeEmpty: "録音内容が空です",
    transcribeTooLarge: "音声ファイルは約 {size}MB で、上限 {max}MB を超えています",
    transcribeFailed: "文字起こしに失敗しました",
    speakEmptyText: "読み上げるテキストが空です",
    speakTextTooLong: "読み上げるテキストが {count} 文字で、1 回の上限 {max} 文字を超えています",
    speakFailed: "音声合成に失敗しました",
  },
  theme: {
    label: "外観",
    system: "システム",
    light: "ライト",
    dark: "ダーク",
  },

  language: {
    label: "表示言語",
    description: "インターフェース言語を選択します。AI の応答言語もこれに追従します。",
  },

  modelSync: {
    emptyTitle: "{scope} の同期後、リストが空です",
    emptyDescription:
      "モデルが 1 つも取得できませんでした。バックエンドの .env にあるサービス資格情報が有効か確認してください。",
    foundNew: "{scope} を {count} 件新たに検出しました",
    updatedDescription: "{scope} のリストを更新しました。セレクターで確認できます。",
    upToDate: "{scope} のリストは最新のです。新規追加はありません。",
    scope: {
      language: "言語モデル",
      image: "画像生成モデル",
      video: "動画生成モデル",
      speech: "音声モデル",
    },
  },
} as const;