export default {
  appName: "Apiapia 助理",
  entering: "正在進入 {app}…",
  appDescription: "Apiapia 助理——一隻擁有長期記憶的智慧貓咪助理",

  notFound: {
    title: "頁面不存在",
    description: "您造訪的網址可能已被刪除，或連結不正確。",
  },

  routeError: {
    title: "頁面載入異常",
    description: "目前頁面執行遇到錯誤。您可以嘗試重新整理重試；若問題持續，請返回對話頁。",
    digest: "錯誤編號：{digest}",
  },

  globalError: {
    title: "應用無法啟動",
    description: "應用初始化遇到錯誤。您可以嘗試重新載入；若持續失敗，請清理瀏覽器快取後重試。",
    reload: "重新載入",
  },
} as const;