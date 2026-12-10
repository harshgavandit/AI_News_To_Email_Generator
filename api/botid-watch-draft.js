import { createHash, createHmac } from "node:crypto";
import { checkBotId } from "botid/server";

export default async function handler(request, response) {
  response.setHeader("Cache-Control", "no-store");
  if (request.method !== "POST") {
    response.setHeader("Allow", "POST");
    return response.status(405).json({ detail: "Use POST for browser verification." });
  }

  const secret = process.env.MAIL_SESSION_SECRET || "";
  if (!["production", "preview"].includes(process.env.VERCEL_ENV) || secret.length < 32) {
    return response.status(503).json({ detail: "Browser verification is unavailable. You can still set the filters directly." });
  }
  const captcha = request.body?.captcha;
  if (typeof captcha !== "string" || !captcha || captcha.length > 2048 || captcha !== captcha.trim()) {
    return response.status(400).json({ detail: "Complete the browser verification and try again." });
  }

  try {
    const verdict = await checkBotId({
      developmentOptions: { isDevelopment: false },
      advancedOptions: { checkLevel: "basic" },
    });
    if (verdict.isBot === false && !verdict.bypassed) {
      const expires = Math.floor(Date.now() / 1000) + 45;
      const digest = createHash("sha256").update(captcha).digest("hex");
      const signature = createHmac("sha256", secret).update(`watch-draft-botid:v1:${expires}:${digest}`).digest("hex");
      return response.status(200).json({ proof: `${expires}.${signature}` });
    }
    return response.status(403).json({ detail: "The browser verification did not pass. Try again or set the filters directly." });
  } catch {
    return response.status(503).json({ detail: "Browser verification is unavailable. You can still set the filters directly." });
  }
}
