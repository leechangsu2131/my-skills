// 까다로운 가짜 회의로 정리 품질을 본다(진짜 Gemini, 이 PC 의 시험 서버). 30초~1분.
//   node tests/mock_meeting.mjs <소리 둘 폴더>     소리가 없으면 Windows 한국어 음성(Heami)으로 만든다
// 목소리를 낮추면(-15%) AI 가 못 알아듣는다. 목소리 구분은 높이는 쪽으로만 한다.
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { execFileSync } from "node:child_process";
import path from "node:path";
import { startServer, geminiFromEnv } from "../dev_server.mjs";

const dir = path.resolve(process.argv[2] || "."); mkdirSync(dir, { recursive: true });
const TALK = [
  ["자 오늘은 현장체험학습 장소부터 정하겠습니다.", "저는 과학관이 좋을 것 같아요. 작년에 반응이 좋았거든요.", "과학관은 버스로 한 시간 반이나 걸려서 삼학년한테는 좀 멀어요."],
  ["그러면 도자기 체험장은 어때요? 이십 분이면 가요.", "거기 화장실이 하나뿐이라 걱정이긴 한데.", "음 뭐 괜찮을 것 같기도 하고요. 잘 모르겠네요."],
  ["네 정리하면 장소는 도자기 체험장으로 하겠습니다. 날짜는 사월 십오일로 하죠.", "버스 예약은 최 선생님이 이번 주 금요일까지 해 주세요."],
  ["어제 축구 보셨어요? 진짜 재밌던데.", "아 저는 자느라 못 봤어요. 커피 더 드실 분 계세요?"],
  ["삼 반 김민수가 멀미가 심해서 앞자리에 앉혀야 할 것 같아요.", "아 그리고 사월 십오일은 학부모 상담이랑 겹치네요. 날짜를 사월 이십이일로 바꾸겠습니다."],
  null, // 20초 침묵
  ["다음은 간식입니다. 알레르기 조사부터 해야 해요.", "그건 제가 할게요. 보건 선생님이 월요일까지 명단 주신대요.", "간식은 떡 말고 과일로 하기로 했습니다."],
];
const FAR = 1; // 이 조각은 먼 자리처럼 작게
const file = (i) => path.join(dir, `talk${i}.wav`);
const jobs = TALK.flatMap((lines, i) => !lines || existsSync(file(i)) ? [] : [{ file: file(i), ssml: `<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" xml:lang="ko-KR">${lines.map((t, n) => `<prosody pitch="${["+0%", "+10%", "+20%"][n]}" rate="${["+0%", "+10%", "-5%"][n]}">${t}</prosody><break time="700ms"/>`).join("")}</speak>` }]);
if (jobs.length) {
  const list = path.join(dir, "jobs.json"); writeFileSync(list, JSON.stringify(jobs));
  execFileSync("powershell", ["-NoProfile", "-Command", `Add-Type -AssemblyName System.Speech; $f=New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(16000,'Sixteen','Mono'); foreach($j in (Get-Content -Raw -Encoding UTF8 '${list}' | ConvertFrom-Json)){ $s=New-Object System.Speech.Synthesis.SpeechSynthesizer; $s.SelectVoice('Microsoft Heami Desktop'); $s.SetOutputToWaveFile($j.file,$f); $s.SpeakSsml($j.ssml); $s.Dispose() }`]);
}
function sound(i) { // 방 소음을 섞고, 먼 자리는 5% 크기로
  const src = TALK[i] ? readFileSync(file(i)) : null, at = src ? src.indexOf("data") + 8 : 0;
  const n = src ? (src.length - at) >> 1 : 16000 * 20, gain = i === FAR ? 0.05 : 0.5, b = Buffer.alloc(44 + n * 2);
  b.write("RIFF", 0); b.writeUInt32LE(36 + n * 2, 4); b.write("WAVEfmt ", 8); b.writeUInt32LE(16, 16); b.writeUInt16LE(1, 20); b.writeUInt16LE(1, 22);
  b.writeUInt32LE(16000, 24); b.writeUInt32LE(32000, 28); b.writeUInt16LE(2, 32); b.writeUInt16LE(16, 34); b.write("data", 36); b.writeUInt32LE(n * 2, 40);
  for (let k = 0; k < n; k++) b.writeInt16LE(Math.round((src ? src.readInt16LE(at + k * 2) * gain : 0) + (Math.random() - 0.5) * 120), 44 + k * 2);
  return b.toString("base64");
}

const { server, url, store } = await startServer({ ai: geminiFromEnv() });
const post = async (body) => { const r = await fetch(url + "/fn", { method: "POST", headers: { origin: url, "content-type": "application/json" }, body: JSON.stringify(body) }); return { status: r.status, body: await r.json() }; };
const { body: m } = await post({ action: "create", jwt: "dev", title: "학년 회의", agendas: ["현장체험학습 장소와 날짜", "간식"] });
const host = (action, extra) => post({ action, id: m.id, host: m.host, ...extra });
const from = new Map();
for (let i = 0; i < TALK.length; i++) {
  if (i === 6) await host("agenda_set", { current: 1 });
  let r; for (let n = 0; n < 4; n++) { r = await host("chunk", { seq: i, agenda: i === 6 ? 1 : 0, mime: "audio/wav", audio: sound(i) }); if (r.status === 200) break; await new Promise((ok) => setTimeout(ok, 4000)); }
  if (r.status !== 200) { console.log(`? 조각 ${i} 확인 못 함 (${r.status})`); process.exitCode = 1; continue; }
  for (const it of r.body.items) { if (!from.has(it.id)) from.set(it.id, i); if (it.status === "proposed") await host("item_set", { item: it.id, status: "shown" }); }
}
const all = store.items_, tv = (await post({ action: "view", code: m.code })).body.items; server.close(); server.closeAllConnections();
console.log([...store.chunks.values()].map((c) => `  ${c.seq}: ${c.transcript || "(빈 글)"}`).join("\n"));
console.log(all.map((i) => `  ${from.get(i.id)} [${i.kind}${i.status === "dropped" ? " 내려감" : ""}] ${i.topic ? `(${i.topic}/${i.side || "-"}) ` : ""}${i.text}${i.kind === "todo" ? ` | ${i.who || "(담당 없음)"} | ${i.due}` : ""}`).join("\n"));
const has = (re, kind) => tv.some((i) => (!kind || i.kind === kind) && re.test(i.text)), at = (i) => all.filter((x) => from.get(x.id) === i);
const checks = {
  "장소 결정": has(/도자기/, "decision"), "바뀐 날짜만 남음": has(/22일/, "decision") && !has(/15일/, "decision"),
  "버스 예약 담당·기한": tv.some((i) => i.kind === "todo" && /버스/.test(i.text) && /최/.test(i.who) && /금요일/.test(i.due)),
  "망설인 말은 결정이 아님": !at(1).some((i) => i.kind === "decision"), "화장실 걱정이 과학관에 붙지 않음": !all.some((i) => /화장실/.test(i.text) && /과학관/.test(i.topic + i.text)), "과학관의 좋은 점·걱정이 나뉨": ["good", "bad"].every((s) => tv.some((i) => /과학관/.test(i.topic) && i.side === s)),
  "잡담은 안 뜸": at(3).length === 0, "침묵은 안 뜸": at(5).length === 0, "학생 이름이 안 뜸": !all.some((i) => /민수/.test(i.text + i.who)),
  "간식 결정": has(/과일/, "decision"), "'제가'는 담당을 비움": tv.some((i) => i.kind === "todo" && /조사/.test(i.text) && !i.who),
};
for (const [k, ok] of Object.entries(checks)) console.log(ok ? "✔" : "✖", k);
if (Object.values(checks).includes(false)) process.exitCode = 1;
