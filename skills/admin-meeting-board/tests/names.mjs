// 말한 이름(학생·선생님)이 회의판에 그대로 남는지 여러 번 본다(진짜 Gemini). 이름은 모두 지어낸 것.
//   node tests/names.mjs [되풀이 수=3]
import { startServer, geminiFromEnv } from "../dev_server.mjs";
const TALK = [
  "3반 김민수가 멀미가 심해서 앞자리에 앉혀야 할 것 같아요. 아 그리고 4월 15일은 학부모 상담이랑 겹치네요. 날짜를 4월 22일로 바꾸겠습니다.",
  "지훈이는 땅콩 알레르기가 있어서 도시락을 따로 준비해야 해요. 그건 박 선생님이 해 주세요.",
  "박서연 학생이랑 이도윤이 자꾸 싸워서 조를 나눠야 할 것 같습니다. 조 편성은 정하늘 선생님이 하기로 했습니다.",
];
const ai = geminiFromEnv(), { server, url } = await startServer({ ai: async (i) => i.audio ? JSON.stringify({ speech: true, text: TALK[text] }) : ai(i) }); let text = 0, bad = 0, n = 0;
const post = async (b) => { const r = await fetch(url + "/fn", { method: "POST", headers: { origin: url, "content-type": "application/json" }, body: JSON.stringify(b) }); return { status: r.status, body: await r.json() }; };
for (let k = 0; k < Number(process.argv[2] || 3); k++) for (text = 0; text < TALK.length; text++) {
  const m = (await post({ action: "create", jwt: "dev", title: "학년 회의", agendas: ["현장체험학습"] })).body; let r;
  for (let t = 0; t < 4; t++) { r = await post({ action: "chunk", id: m.id, host: m.host, seq: 0, agenda: 0, mime: "audio/wav", audio: "A".repeat(200) }); if (r.status === 200) break; await new Promise((ok) => setTimeout(ok, 3000)); }
  if (r.status !== 200) { console.log("? 확인 못 함", r.status); process.exitCode = 1; continue; }
  const all = r.body.items.map((i) => [i.topic, i.text, i.who].join(" ")).join(" | "), lost = ![/민수/, /지훈/, /서연.*도윤|도윤.*서연/][text].test(all); n++; if (lost) bad++;
  if (lost || !k) console.log(lost ? "✖" : "✔", all);
  if (text === 2 && !/하늘/.test(all)) console.log("  (선생님 이름이 빠짐)");
}
server.close(); server.closeAllConnections(); console.log(`이름이 빠진 것 ${bad}/${n}`); if (bad) process.exitCode = 1;
