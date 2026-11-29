"use client";

import { useEffect } from "react";
import { startAppResumeWatcher } from "@/lib/appResume";

export const AppResumeInit: React.FC = () => {
  useEffect(() => {
    startAppResumeWatcher();
  }, []);

  return null;
};
