"use client";

import Link from "next/link";
import { Cat } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useI18n } from "@/i18n";

export default function NotFound() {
  const { t } = useI18n();

  return (
    <main className="flex h-dvh flex-col items-center justify-center gap-4 bg-background px-6 text-center">
      <div className="mb-1 flex h-14 w-14 items-center justify-center rounded-2xl bg-primary/10 text-primary">
        <Cat className="h-7 w-7" />
      </div>
      <p className="font-mono text-xs tracking-widest text-muted-foreground">404</p>
      <h1 className="text-lg font-semibold">{t("meta.notFound.title")}</h1>
      <p className="max-w-sm text-sm text-muted-foreground">
        {t("meta.notFound.description")}
      </p>
      <Button asChild className="rounded-2xl">
        <Link href="/chat">{t("chat.history.backToChat")}</Link>
      </Button>
    </main>
  );
}