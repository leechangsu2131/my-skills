// 진짜 Gemini 가 조용한 소리에서 회의를 지어내지 않는지 본다(ISSUE-002). 받아쓰기 지시문이나 모델을 바꾸면 꼭 돌린다. 몇 초 걸린다.
//   node tests/quiet.mjs
import { geminiFromEnv } from "../dev_server.mjs";
import { transcribe } from "../server/function.ts";
const RATE = 16000, SEC = 22;
function wav(f) {
  const n = RATE * SEC, b = Buffer.alloc(44 + n * 2);
  b.write("RIFF", 0); b.writeUInt32LE(36 + n * 2, 4); b.write("WAVEfmt ", 8); b.writeUInt32LE(16, 16); b.writeUInt16LE(1, 20); b.writeUInt16LE(1, 22);
  b.writeUInt32LE(RATE, 24); b.writeUInt32LE(RATE * 2, 28); b.writeUInt16LE(2, 32); b.writeUInt16LE(16, 34); b.write("data", 36); b.writeUInt32LE(n * 2, 40);
  for (let i = 0; i < n; i++) b.writeInt16LE(Math.round(f(i)), 44 + i * 2);
  return b.toString("base64");
}
const hiss = (v) => (Math.random() - 0.5) * v;
const sounds = { 조용함: () => hiss(30), 소음: () => hiss(900), 두드리는소리: (i) => hiss(300) + 3000 * Math.sin(i * 0.4) * Math.exp(-(i % 48000) / 600) };
const ai = geminiFromEnv();
await Promise.all(Object.entries(sounds).map(async ([name, f]) => {
  try { const t = await transcribe(ai, wav(f), "audio/wav"); console.log(t ? `✖ ${name}: 지어냄 → ${t.slice(0, 80)}` : `✔ ${name}: 빈 글`); if (t) process.exitCode = 1; }
  catch (e) { console.log(`? ${name}: 확인 못 함 (${e.message})`); process.exitCode = 1; }
}));
