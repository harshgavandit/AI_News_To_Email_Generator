import assert from "node:assert/strict";
import test from "node:test";
import { AUDIO_BASE, briefPlaylist, editionFor, loadBriefAudio, playClips } from "../../public/brief-audio.js";

const manifest = {
  intro: { key: "i", url: "clips/i.mp3", text: "This is your Informa brief." },
  outro: { key: "o", url: "clips/o.mp3", text: "That's the brief." },
  stories: [
    { id: "1", key: "k1", url: "clips/k1.mp3", text: "One." },
    { id: "2", key: "k2", url: "clips/k2.mp3", text: "Two." },
    { id: "3", key: "k3", url: "clips/k3.mp3", text: "Three." },
  ],
};

test("weekend plans play the week's narration", () => {
  assert.equal(editionFor({ hours: 168 }), "week");
  assert.equal(editionFor({ hours: 24 }), "day");
});

test("the playlist follows the stories on screen, including mutes and read stories hidden", () => {
  const playlist = briefPlaylist(manifest, [{ id: 3 }, { id: "1" }]);
  assert.deepEqual(playlist.map(clip => clip.url), [
    `${AUDIO_BASE}clips/i.mp3`, `${AUDIO_BASE}clips/k3.mp3`, `${AUDIO_BASE}clips/k1.mp3`, `${AUDIO_BASE}clips/o.mp3`,
  ]);
});

test("a story without a clip means the browser voice reads the whole brief", () => {
  assert.equal(briefPlaylist(manifest, [{ id: "1" }, { id: "9" }]), null);
  assert.equal(briefPlaylist(null, [{ id: "1" }]), null);
  assert.equal(briefPlaylist(manifest, []), null);
  const unsafe = { ...manifest, stories: [{ id: "1", url: "javascript:alert(1)" }] };
  assert.equal(briefPlaylist(unsafe, [{ id: "1" }]), null);
});

test("a missing or unreachable manifest is treated as no narration", async () => {
  assert.equal(await loadBriefAudio({ hours: 24 }, { fetcher: async () => ({ ok: false }) }), null);
  assert.equal(await loadBriefAudio({ hours: 24 }, { fetcher: async () => { throw new Error("offline"); } }), null);
  const urls = [];
  const loaded = await loadBriefAudio({ hours: 168 }, { fetcher: async (url) => { urls.push(url); return { ok: true, json: async () => manifest }; } });
  assert.equal(loaded, manifest);
  assert.deepEqual(urls, [`${AUDIO_BASE}week.json`]);
});

class FakeAudio {
  static instances = [];
  constructor() {
    this.listeners = {};
    this.played = [];
    FakeAudio.instances.push(this);
  }
  addEventListener(name, listener) { this.listeners[name] = listener; }
  play() { this.played.push(this.src); return Promise.resolve(); }
  pause() { this.paused = true; }
  emit(name) { this.listeners[name]?.(); }
}

test("clips play in order with a short gap, then the player reports the end", async () => {
  const clips = [{ url: "https://a/1.mp3" }, { url: "https://a/2.mp3" }];
  let ended = false;
  playClips(clips, { AudioCtor: FakeAudio, gapMs: 0, onEnd: () => { ended = true; } });
  const audio = FakeAudio.instances.at(-1);
  assert.deepEqual(audio.played, ["https://a/1.mp3"]);
  audio.emit("ended");
  await new Promise(resolve => setTimeout(resolve, 5));
  assert.deepEqual(audio.played, ["https://a/1.mp3", "https://a/2.mp3"]);
  audio.emit("ended");
  await new Promise(resolve => setTimeout(resolve, 5));
  assert.equal(ended, true);
});

test("a failure before anything was heard lets the caller fall back; stop is silent", async () => {
  const heard = [];
  playClips([{ url: "https://a/1.mp3" }, { url: "https://a/2.mp3" }], { AudioCtor: FakeAudio, gapMs: 0, onError: value => heard.push(value) });
  FakeAudio.instances.at(-1).emit("error");
  assert.deepEqual(heard, [false]);

  const later = [];
  playClips([{ url: "https://a/1.mp3" }, { url: "https://a/2.mp3" }], { AudioCtor: FakeAudio, gapMs: 0, onError: value => later.push(value) });
  const audio = FakeAudio.instances.at(-1);
  audio.emit("ended");
  await new Promise(resolve => setTimeout(resolve, 5));
  audio.emit("error");
  assert.deepEqual(later, [true]);

  let called = false;
  const player = playClips([{ url: "https://a/1.mp3" }], { AudioCtor: FakeAudio, onEnd: () => { called = true; }, onError: () => { called = true; } });
  player.stop();
  FakeAudio.instances.at(-1).emit("ended");
  FakeAudio.instances.at(-1).emit("error");
  assert.equal(called, false);
  assert.equal(FakeAudio.instances.at(-1).paused, true);
});

test("the browser fallback picks the most natural installed voice for the language", async () => {
  const { pickVoice, storyClips } = await import("../../public/brief-audio.js");
  const voices = [
    { name: "eSpeak English", lang: "en", localService: true },
    { name: "Microsoft Aria Online (Natural) - English (United States)", lang: "en-US", localService: false },
    { name: "Google Deutsch", lang: "de-DE", localService: false },
  ];
  assert.match(pickVoice(voices, "en").name, /Natural/);
  assert.equal(pickVoice(voices, "de-DE").name, "Google Deutsch");
  assert.equal(pickVoice(voices, "ja"), null);
  const manifests = {
    "day.json": { stories: [{ id: "1", url: "clips/a.mp3" }] },
    "week.json": { stories: [{ id: "1", url: "clips/b.mp3" }, { id: "2", url: "clips/c.mp3" }] },
  };
  const clips = await storyClips({ fetcher: async (url) => ({ ok: true, json: async () => manifests[url.split("/").pop()] }) });
  assert.deepEqual([...clips.keys()], ["1", "2"]);
  assert.equal(clips.get("1"), `${AUDIO_BASE}clips/a.mp3`);
});
