export const LOCALES = ["zh-CN", "zh-TW", "en", "ja"] as const;

export type Locale = (typeof LOCALES)[number];

/** Keep in sync with backend core/config.py DEFAULT_LOCALE. */
export const DEFAULT_LOCALE: Locale = "zh-CN";

export const LOCALE_STORAGE_KEY = "apiapia_locale";

export function isLocale(value: unknown): value is Locale {
  return typeof value === "string" && (LOCALES as readonly string[]).includes(value);
}

export type TranslateValues = Record<string, string | number | undefined>;

export type MessageKeys<T> = {
  [K in keyof T & string]: T[K] extends string ? K : `${K}.${MessageKeys<T[K]>}`;
}[keyof T & string];

export type PluralKeys<T> = MessageKeys<T> extends infer K
  ? K extends `${infer Base}_one`
    ? Base
    : never
  : never;

export type Widen<T> = T extends string ? string : { [K in keyof T]: Widen<T[K]> };

export interface LocaleMeta {
  nativeName: string;
  englishName: string;
  intlTag: string;
  shortName: string;
  isoCode: string;
}
