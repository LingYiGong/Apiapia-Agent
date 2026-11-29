import type { LucideIcon } from "lucide-react";
import type { ModelOption } from "@/lib/models";

export interface ModelFilterGroup {
  key: string;
  label: string;
  description?: string;
  count: number;
  distinctCount?: number;
  icon?: LucideIcon;
  available: boolean;
  match: (o: ModelOption) => boolean;
}

export const allFilterMatch = () => true;
