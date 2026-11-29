import type { SearchResultItem } from "@/types";
import { getMediaImageUrl } from "@/lib/api";
import { getTranslator, resolveStoredLocale } from "@/i18n";

const IMG_RE =
  /!\[([^\]]*)\]\(((?:data:image\/[^;)]+;base64,[A-Za-z0-9+/=]+)|(?:https?:\/\/[^\s)]+)|(?:\/api\/media\/images\/[0-9a-f]{32}))\)/gi;
const RAW_IMG_RE = /(data:image\/[a-zA-Z0-9.+_-]+;base64,[A-Za-z0-9+/=]+)/g;
const DOC_RE = /📄\s*\*{0,2}\[?(?:附件文件|附件文档|附带文件):\s*([^\]\*\n]+)\]?\*{0,2}/gi;
const MEDIA_REF_RE = /^\/api\/media\/images\/([0-9a-f]{32})$/;

function resolveImageUrl(raw: string): string {
  const refMatch = MEDIA_REF_RE.exec(raw);
  return refMatch ? getMediaImageUrl(refMatch[1]) : raw;
}

export interface ParsedUserMessage {
  text: string;
  images: { name: string; url: string }[];
  docs: string[];
}

function fallbackImageName(): string {
  return getTranslator(resolveStoredLocale())("chat.markdown.imageAlt");
}

// Array.from avoids es5 downlevelIteration errors on RegExpStringIterator.
function collect(source: string, re: RegExp): RegExpExecArray[] {
  return Array.from(source.matchAll(re));
}

export function parseUserMessage(content: string): ParsedUserMessage {
  if (!content) return { text: "", images: [], docs: [] };

  const images: { name: string; url: string }[] = [];
  const docs: string[] = [];

  for (const match of collect(content, IMG_RE)) {
    images.push({ name: match[1] || fallbackImageName(), url: resolveImageUrl(match[2]) });
  }

  if (images.length === 0 && content.includes("data:image/")) {
    for (const match of collect(content, RAW_IMG_RE)) {
      images.push({ name: fallbackImageName(), url: match[1] });
    }
  }

  for (const match of collect(content, DOC_RE)) {
    docs.push(match[1].trim());
  }

  const text = content.replace(IMG_RE, "").replace(RAW_IMG_RE, "").replace(DOC_RE, "").trim();

  return { text, images, docs };
}

export function stripAttachmentMarkup(content: string): string {
  if (!content) return "";
  return content
    .replace(IMG_RE, "")
    .replace(RAW_IMG_RE, "")
    .replace(DOC_RE, "")
    .replace(/\r\n/g, "\n")
    .trim();
}

export function parseSearchResults(raw: unknown): SearchResultItem[] {
  if (!raw) return [];
  if (Array.isArray(raw)) return raw as SearchResultItem[];
  if (typeof raw === "string") {
    try {
      const parsed = JSON.parse(raw);
      if (Array.isArray(parsed)) return parsed as SearchResultItem[];
    } catch {
      return [];
    }
  }
  return [];
}
