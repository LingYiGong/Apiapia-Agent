"use client";

// Prevents resume-refresh from overwriting unsaved inline message edits.
export const messageEditingRef: { current: boolean } = { current: false };
export const messageEditGuardFlag = messageEditingRef;
