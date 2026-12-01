export default {
  action: {
    confirm: "Confirm",
    cancel: "Cancel",
    save: "Save",
    close: "Close",
    retry: "Try again",
    processing: "Working…",
  },

  time: {
    justNow: "just now",
    minutesAgo_one: "{n} minute ago",
    minutesAgo_other: "{n} minutes ago",
    hoursAgo_one: "{n} hour ago",
    hoursAgo_other: "{n} hours ago",
    daysAgo_one: "{n} day ago",
    daysAgo_other: "{n} days ago",
    monthDay: "{month}/{day}",
  },

  timeGroups: {
    last24h: "Last 24 hours",
    last3d: "Last 3 days",
    last7d: "Last 7 days",
    earlier: "Earlier",
    pinnedConversations: "Pinned",
    pinnedMemories: "Pinned",
  },

  error: {
    operationFailed: "Something went wrong",
    copyFailed: "Copy failed, please copy manually",
  },

  a11y: {
    mobileTabBar: "Bottom tab bar",
  },

  account: {
    menu: "Account menu for {username}",
    adminReady: "Super admin privileges active",
    standardUser: "Signed in as a standard user",
    adminBadge: "Admin",
    standardBadge: "Standard",
    logout: "Sign out",
  },

  speech: {
    transcribeEmpty: "The recording is empty",
    transcribeTooLarge: "The audio file is about {size}MB, over the {max}MB limit",
    transcribeFailed: "Transcription failed",
    speakEmptyText: "There is no text to read aloud",
    speakTextTooLong: "The text is {count} characters, over the {max} per request",
    speakFailed: "Speech synthesis failed",
  },
  theme: {
    label: "Appearance",
    system: "System",
    light: "Light",
    dark: "Dark",
  },

  language: {
    label: "Language",
    description: "Choose the interface language. The assistant replies in this language too.",
  },

  modelSync: {
    emptyTitle: "{scope} list is empty after syncing",
    emptyDescription:
      "No models were returned. Check that the service credentials in the backend .env are valid.",
    foundNew: "Found {count} new {scope}",
    updatedDescription: "The {scope} list has been updated. Check it in the picker.",
    upToDate: "The {scope} list is already up to date. Nothing new.",
    scope: {
      language: "chat model",
      image: "image model",
      video: "video model",
      speech: "speech model",
    },
  },
} as const;