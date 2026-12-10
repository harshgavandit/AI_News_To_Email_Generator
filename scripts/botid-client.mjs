import { initBotId } from "botid/client/core";

initBotId({
  protect: [{ path: "/api/botid-watch-draft", method: "POST", advancedOptions: { checkLevel: "basic" } }],
});
