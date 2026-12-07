"use client";

import React from "react";
import { TasksView } from "@/components/tasks/TasksView";
import { MobileSpaRedirect } from "@/components/common/MobileSpaRedirect";

export default function TasksPage() {
  return (
    <MobileSpaRedirect tab="tasks">
      <TasksView />
    </MobileSpaRedirect>
  );
}
