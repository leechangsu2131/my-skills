// 말로 고치기: "아니아니 결정 안 됐는데" → 내려감, "22일이 아니라 23일" → 바뀜, 그냥 반대 의견 → 그대로(진짜 Gemini, 10~20초)
import { startServer, geminiFromEnv } from "../dev_server.mjs";
const ai = geminiFromEnv(); let text = "";
const { server, url } = await startServer({ ai: async (i) => i.audio ? JSON.stringify({ speech: true, text }) : ai(i) });
const post = async (b) => { const r = await fetch(url + "/fn", { method: "POST", headers: { origin: url, "content-type": "application/json" }, body: JSON.stringify(b) }); return { status: r.status, body: await r.json() }; };
const wait = (ms) => new Promise((ok) => setTimeout(ok, ms));
async function talk(...lines) {
  const m = (await post({ action: "create", jwt: "dev", title: "학년 회의", agendas: ["현장체험학습"] })).body, H = { id: m.id, host: m.host }; let fixed = [];
  for (let n = 0; n < lines.length; n++) {
    text = lines[n]; let r; for (let t = 0; t < 4; t++) { r = await post({ ...H, action: "chunk", seq: n, agenda: 0, mime: "audio/wav", audio: "A".repeat(200) }); if (r.status === 200) break; await wait(3000); }
    if (r.status !== 200) throw new Error("조각 " + r.status); fixed = fixed.concat(r.body.fixed || []);
    for (const i of r.body.items) if (i.status === "proposed") await post({ ...H, action: "item_set", item: i.id, status: "shown" });
  }
  const tv = (await post({ action: "view", code: m.code })).body.items.filter((i) => i.kind !== "opinion").map((i) => `${i.kind}:${i.text}`); console.log("  TV", tv, "고침", fixed.map((f) => f.text + (f.by ? " → " + f.by : " ✕"))); return tv.join(" ");
}
const A = "그럼 장소는 도자기 체험장으로 하겠습니다. 날짜는 4월 22일로 하죠.", checks = {};
let t = await talk(A, "아니아니 날짜는 아직 결정 안 되었는데요? 학부모 상담 날짜부터 보고 이야기해야죠."); checks["안 정한 결정이 내려감"] = !/22일/.test(t) && /도자기/.test(t);
t = await talk(A, "아 잠깐만요. 22일이 아니라 23일이에요. 23일로 고쳐 주세요."); checks["날짜가 바뀜"] = /23일/.test(t) && !/22일/.test(t) && /도자기/.test(t);
t = await talk(A, "아니 근데 저는 과학관이 더 좋은 것 같아요. 도자기는 작년에도 안 좋아했거든요."); checks["반대 의견만으로는 안 내려감"] = /도자기/.test(t) && /22일/.test(t);
t = await talk("장소는 과학관으로 정하죠. 아니아니 아직 결정 안 됐어요. 더 들어 봅시다."); checks["한 조각에서 뒤집은 것은 안 뜸"] = !/decision:(?!다음에)/.test(t);
t = await talk(A + " 버스 예약은 최 선생님이 해 주세요.", "버스 예약은 안 해도 돼요. 학교 버스가 있어서 그건 취소할게요."); checks["할 일이 내려감"] = !/버스 예약/.test(t);
server.close(); server.closeAllConnections();
for (const [k, ok] of Object.entries(checks)) console.log(ok ? "✔" : "✖", k);
if (Object.values(checks).includes(false)) process.exitCode = 1;
