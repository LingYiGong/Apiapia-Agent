/**
 * 应用外壳文案：文档标题、404 / 错误边界。
 *
 * metadata.title 本身仍由 app/layout.tsx 的静态 export 决定（Next 的 metadata
 * 只能在服务端构建期产出），所以那一条保留中文原文；其余动态文案都走词典。
 */
export default {
  appName: "Apiapia 助理",
  entering: "正在进入 {app}…",
  appDescription: "Apiapia 助理——一只拥有长期记忆的智能猫咪助理",

  notFound: {
    title: "页面不存在",
    description: "你访问的地址可能已被删除，或链接不正确。",
  },

  routeError: {
    title: "页面加载异常",
    description: "当前页面运行遇到错误。您可以尝试刷新重试；若问题持续，请返回对话页。",
    digest: "错误编号：{digest}",
  },

  globalError: {
    title: "应用无法启动",
    description: "应用初始化遇到错误。您可以尝试重新加载；若持续失败，请清理浏览器缓存后重试。",
    reload: "重新加载",
  },
} as const;