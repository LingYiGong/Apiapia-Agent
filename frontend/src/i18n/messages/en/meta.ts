/**
 * App-shell copy: document title, 404, error boundaries.
 *
 * `metadata.title` itself stays Chinese in app/layout.tsx — Next.js can only
 * emit metadata at build time on the server, so it cannot follow a locale the
 * client picked after hydration. Everything else in here is dynamic.
 */
export default {
  appName: "Apiapia Assistant",
  entering: "Opening {app}…",
  appDescription: "Apiapia Assistant — A smart cat assistant with long-term memory",

  notFound: {
    title: "Page not found",
    description: "This address may have been removed, or the link is wrong.",
  },

  routeError: {
    title: "Page loading error",
    description:
      "This page hit an error. You can retry; if it keeps happening, head back to the chat.",
    digest: "Error ID: {digest}",
  },

  globalError: {
    title: "The app failed to start",
    description:
      "An error occurred during initialisation. Try reloading; if it persists, clear this site's data and retry.",
    reload: "Reload",
  },
} as const;