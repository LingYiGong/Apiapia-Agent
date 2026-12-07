import common from "./common";
import nav from "./nav";
import auth from "./auth";
import meta from "./meta";
import chat from "./chat";
import memory from "./memory";
import tasks from "./tasks";
import settings from "./settings";
import usage from "./usage";

import type { Widen } from "../../types";
import type { messages as zhCN } from "../zh-CN";

type Messages = Widen<typeof zhCN>;

export const messages: Messages = {
  common,
  nav,
  auth,
  meta,
  chat,
  memory,
  tasks,
  settings,
  usage,
};