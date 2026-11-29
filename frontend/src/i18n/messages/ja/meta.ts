/**
 * アプリシェルの文言：ドキュメントタイトル、404、エラーバウンダリー。
 *
 * `metadata.title` 自体は app/layout.tsx のまま中国語のまま。Next.js の
 * metadata はサーバー側のビルド時にしか出力できず、ハイドレーション後に
 * クライアントが選んだ言語を追従できないため。
 */
export default {
  appName: "Apiapia アシスタント",
  entering: "{app} を起動しています…",
  appDescription: "Apiapia アシスタント — 長期記憶をもつ賢い猫のアシスタント",

  notFound: {
    title: "ページが見つかりません",
    description: "このアドレスは削除されたか、リンクが間違っている可能性があります。",
  },

  routeError: {
    title: "ページの読み込みエラー",
    description:
      "このページでエラーが発生しました。再試行できます。繰り返し発生する場合はチャットに戻ってください。",
    digest: "エラー ID: {digest}",
  },

  globalError: {
    title: "アプリを起動できませんでした",
    description:
      "初期化中にエラーが発生しました。再読み込みしてください。解決しない場合はこのサイトのデータを消去してからお試しください。",
    reload: "再読み込み",
  },
} as const;