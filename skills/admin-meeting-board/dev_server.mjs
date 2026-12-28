// 이 PC 에서 회의판을 통째로 돌려 보는 시험 서버. 저장은 메모리(끄면 사라짐), 받아쓰기는 진짜 Gemini(--fake 면 가짜).
//   node dev_server.mjs [--port 8790] [--fake]   → http://localhost:8790/
import http from "node:http";
import { readFile } from "node:fs/promises";
import { randomUUID } from "node:crypto";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";
import path from "node:path";
import { createHandler, callGemini, geminiLiveKey } from "./server/function.ts";

const HERE = path.dirname(fileURLToPath(import.meta.url));

export function memoryStore() {
  const meetings = [], items = [], chunks = new Map();
  const copy = (v) => v ? structuredClone(v) : null;
  return {
    meetings, items_: items, chunks,
    async createMeeting(row) {
      if (meetings.some((m) => m.code === row.code)) return null;
      const m = { id: randomUUID(), current: 0, created_at: new Date().toISOString(), ended_at: null, ...row };
      meetings.push(m); return copy(m);
    },
    async byCode(code) { return copy(meetings.find((m) => m.code === code)); },
    async byId(id) { return copy(meetings.find((m) => m.id === id)); },
    async updateMeeting(id, patch) { Object.assign(meetings.find((m) => m.id === id), patch); },
    async items(id) { return structuredClone(items.filter((i) => i.meeting_id === id)); },
    async addItems(rows) { for (const r of rows) items.push({ id: randomUUID(), created_at: new Date().toISOString(), ...r }); },
    async updateItem(mid, id, patch) { const i = items.find((x) => x.meeting_id === mid && x.id === id); return i ? copy(Object.assign(i, patch)) : null; },
    async claimChunk(mid, seq, agenda) {
      const k = mid + seq, c = chunks.get(k);
      if (c) return c.done ? "done" : "busy";
      chunks.set(k, { mid, seq, agenda, done: false, transcript: "", at: new Date().toISOString() }); return "new";
    },
    async finishChunk(mid, seq, transcript) { Object.assign(chunks.get(mid + seq), { done: true, transcript }); },
    async releaseChunk(mid, seq) { chunks.delete(mid + seq); },
    async recent(mid) { return [...chunks.values()].filter((c) => c.mid === mid && c.done).reverse().slice(0, 6).map((c) => ({ text: c.transcript, at: c.at })); },
    async tail(mid, seq) { return [...chunks.values()].filter((c) => c.mid === mid && c.done && c.seq < seq).sort((a, b) => b.seq - a.seq)[0]?.transcript ?? ""; },
  };
}

const geminiKey = () => {
  const env = createRequire(import.meta.url)("../_shared/skill_env.js").envValues("admin-meeting-board");
  const key = env.GEMINI_API_KEY || env.GEMINI_API_KEY_FROM_VAULT_NOTE;
  if (!key) throw new Error("중앙 .env 에 GEMINI_API_KEY 가 없어요.");
  return { env, key };
};
export const liveFromEnv = () => { const { env, key } = geminiKey(); return () => geminiLiveKey(key, env.MT_LIVE_MODEL || "gemini-transcribe-live-1"); };
export function geminiFromEnv() {
  const { env, key } = geminiKey();
  const models = [env.MT_GEMINI_MODEL || "gemini-3.1-flash-lite", env.MT_GEMINI_FALLBACK || "gemini-3.5-flash-lite"];
  return (input) => callGemini(key, models, input);
}

export function startServer({ port = 0, ai, liveKey, store = memoryStore() }) {
  let handler;
  const server = http.createServer(async (req, res) => {
    const url = new URL(req.url, "http://localhost");
    if (url.pathname === "/fn") {
      const parts = []; for await (const c of req) parts.push(c);
      const r = await handler(new Request("http://localhost/fn", { method: req.method, headers: req.headers, body: req.method === "POST" ? Buffer.concat(parts) : undefined }));
      res.writeHead(r.status, Object.fromEntries(r.headers)); res.end(await r.text()); return;
    }
    const name = url.pathname === "/" ? "index.html" : url.pathname.slice(1);
    if (!/^(fonts\/)?[\w-]+\.(html|js|css|woff2)$/.test(name)) { res.writeHead(404); res.end(); return; }
    try {
      const body = await readFile(path.join(HERE, "web", name));
      res.writeHead(200, { "Content-Type": { html: "text/html", js: "text/javascript", css: "text/css", woff2: "font/woff2" }[name.split(".").pop()] + "; charset=utf-8" }); res.end(body);
    } catch { res.writeHead(404); res.end(); }
  });
  return new Promise((ok) => server.listen(port, "127.0.0.1", () => {
    const p = server.address().port;
    handler = createHandler({ store, ai, liveKey, origins: [`http://localhost:${p}`], isTeacher: async (jwt) => jwt === "dev" });
    ok({ server, store, url: `http://localhost:${p}` });
  }));
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const at = process.argv.indexOf("--port");
  const ai = process.argv.includes("--fake") ? async (i) => i.audio ? JSON.stringify({ speech: true, text: "시험" }) : JSON.stringify({ items: [{ kind: "opinion", text: "시험 의견", who: "", due: "", replaces: 0 }] }) : geminiFromEnv();
  const { url } = await startServer({ port: at > 0 ? Number(process.argv[at + 1]) : 8790, ai, liveKey: process.argv.includes("--fake") ? undefined : liveFromEnv() });
  console.log(`회의판 시험 서버: ${url}/  (폰 화면)  ${url}/tv.html (TV 화면)`);
}
