import { node, requestJSON, sourceList } from "./evidence-ui.js";

async function getTurnstile() {
  if (!window.turnstile) {
    const script = document.createElement("script");
    script.src = "https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit";
    let timeout;
    try {
      await new Promise((resolve, reject) => {
        const unavailable = () => reject(new Error("Browser verification could not load. Try again or set the filters directly."));
        script.addEventListener("load", resolve, { once: true });
        script.addEventListener("error", unavailable, { once: true });
        timeout = setTimeout(unavailable, 12000);
        document.head.append(script);
      });
    } catch (error) {
      script.remove();
      throw error;
    } finally {
      clearTimeout(timeout);
    }
  }
  return window.turnstile;
}

export function initRuleBuilder(save) {
  const builder = document.getElementById("rule-builder");
  const form = document.getElementById("watch-rule-form");
  const draft = document.getElementById("watch-rule-draft");
  const status = document.getElementById("watch-rule-status");
  const matches = document.getElementById("watch-rule-matches");
  const preview = document.getElementById("watch-rule-preview");
  const captcha = document.getElementById("watch-rule-captcha");
  const captchaUnavailable = document.getElementById("watch-rule-captcha-unavailable");
  const draftButton = draft.querySelector("button");
  const technology = form.elements.namedItem("technology");
  const trigger = form.elements.namedItem("event");
  const selected = new URLSearchParams(location.search).get("watch-tech");
  let busy = false;
  let siteKey = null;
  let requiresBotId = false;

  async function verifyBrowser() {
    const turnstile = await getTurnstile();
    let widget;
    try {
      return await new Promise((resolve, reject) => {
        const failed = () => {
          reject(new Error("Browser verification did not finish. Try again or set the filters directly."));
          return true;
        };
        widget = turnstile.render(captcha, {
          sitekey: siteKey,
          action: "draft_technology_watch",
          "response-field": false,
          retry: "never",
          "refresh-expired": "never",
          "refresh-timeout": "never",
          callback: resolve,
          "error-callback": failed,
          "expired-callback": failed,
          "timeout-callback": failed,
          "unsupported-callback": failed,
        });
      });
    } finally {
      if (widget != null) turnstile.remove(widget);
    }
  }

  function setFilters() {
    for (const name of ["version", "region"]) {
      const field = form.elements.namedItem(name);
      field.disabled = name === "version" ? trigger.value === "status" : trigger.value !== "status";
      if (field.disabled) field.value = "";
    }
  }
  function watch() {
    const rule = Object.fromEntries(new FormData(form));
    const details = [rule.version && `version mentioned: ${rule.version}`, rule.region && `region mentioned: ${rule.region}`];
    const query = [technology.selectedOptions[0]?.textContent, trigger.selectedOptions[0]?.textContent, ...details].filter(Boolean).join(" · ");
    return { id: crypto.randomUUID(), topic: "all", query, rule };
  }
  async function perform(button, run, { independent = false } = {}) {
    if (button.disabled || (!independent && busy)) return;
    if (!independent) busy = true;
    button.disabled = true;
    try { await run(); }
    catch (error) { status.textContent = error.message; }
    finally {
      if (!independent) busy = false;
      button.disabled = false;
    }
  }
  trigger.addEventListener("change", setFilters);
  form.addEventListener("input", () => matches.replaceChildren());
  draft.addEventListener("submit", (event) => {
    event.preventDefault();
    if (!siteKey) return;
    perform(event.submitter || draftButton, async () => {
      const body = Object.fromEntries(new FormData(draft));
      status.textContent = "Complete the browser verification to prepare a draft…";
      if (requiresBotId) await import("./botid-client.js");
      body.captcha = await verifyBrowser();
      if (requiresBotId) {
        const { proof } = await requestJSON("/api/botid-watch-draft", { method: "POST", body: { captcha: body.captcha } });
        body.botid_proof = proof;
      }
      status.textContent = "Preparing a draft…";
      const data = await requestJSON("/api/intelligence/watch-draft", { method: "POST", body });
      if (data.rule) {
        for (const [name, value] of Object.entries(data.rule)) form.elements.namedItem(name).value = value;
        setFilters();
        technology.focus();
      }
      matches.replaceChildren();
      status.textContent = data.notice;
    }, { independent: true });
  });
  preview.addEventListener("click", () => perform(preview, async () => {
    if (!form.reportValidity()) return;
    status.textContent = "Checking the last 48 hours…";
    matches.replaceChildren();
    const data = await requestJSON("/api/intelligence/watch", { method: "POST", body: { watches: [watch()] } });
    const rows = data.watches[0].evidence;
    status.textContent = rows.length ? `${rows.length} archive records match these filters.` : "No matching archive records in the last 48 hours.";
    if (rows.length) matches.append(sourceList(rows));
  }));
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    perform(event.submitter || form.querySelector('button[type="submit"]'), async () => {
      status.textContent = await save(watch()) ? "Alert saved. Matching updates will appear with your other alerts." : "The alert was not saved. Check the alert list below.";
    });
  });
  draftButton.disabled = true;
  for (const button of form.querySelectorAll("button")) button.disabled = true;
  requestJSON("/api/intelligence/technologies").then(({ technologies, watch_events: triggers, watch_draft_site_key, watch_draft_botid }) => {
    technology.replaceChildren(...technologies.map((row) => new Option(row.name, row.id)));
    trigger.replaceChildren(...Object.entries(triggers).map(([key, label]) => new Option(label, key)));
    if (technologies.some((row) => row.id === selected)) { technology.value = selected; builder.open = true; }
    setFilters();
    siteKey = watch_draft_site_key;
    requiresBotId = watch_draft_botid === true;
    draftButton.disabled = !siteKey;
    captchaUnavailable.hidden = Boolean(siteKey);
    for (const button of form.querySelectorAll("button")) button.disabled = false;
  }).catch(() => status.replaceChildren(node("span", "Technology rule options could not be loaded.")));
}
