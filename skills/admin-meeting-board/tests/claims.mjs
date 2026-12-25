// 말을 글로 넣어 주장·근거·걱정·미룸이 제대로 나뉘는지 본다(진짜 Gemini, 10~20초). 받아쓰기는 거치지 않는다.
//   node tests/claims.mjs
import { startServer, geminiFromEnv } from "../dev_server.mjs";
const TALK = [
  "내년 운동회를 어떻게 할지 이야기해 봅시다. 의견 있으신 분. 예 저는 내년에는 운동회를 안 했으면 좋겠습니다. 왜냐면 너무 경쟁식이 되고",
  "경쟁이 되다 보면 교육적인 효과가 없는 것 같습니다. 음 좋은 의견 감사합니다. 다른 의견 있으십니까?",
  "저는 뭐 운동회 해도 괜찮을 것 같은데요. 업체 부르면 애들이 좋아하잖아요. 그렇군요.",
  "운동회는 다음 회의 때 다시 이야기하는 걸로 하시죠. 예. 그러면 하계회로 넘어가겠습니다. 하계회는 올해 운동회도 했는데 둘 다 하니까 좀 힘들었거든요. 그래서",
  "전체가 하지는 말고 희망하는 학년만 하면 어떨까요. 아 희망하는 학년만요? 예. 근데 학부모님들이 서운해하실 수도 있어요.",
];
const ai = geminiFromEnv(); let n = -1;
const { server, url, store } = await startServer({ ai: async (i) => i.audio ? JSON.stringify({ speech: true, text: TALK[n] }) : ai(i) });
const post = async (b) => { const r = await fetch(url + "/fn", { method: "POST", headers: { origin: url, "content-type": "application/json" }, body: JSON.stringify(b) }); return { status: r.status, body: await r.json() }; };
const m = (await post({ action: "create", jwt: "dev", title: "회의", agendas: ["운동회와 학예회"] })).body;
for (n = 0; n < TALK.length; n++) for (let t = 0; t < 4; t++) { const r = await post({ action: "chunk", id: m.id, host: m.host, seq: n, agenda: 0, mime: "audio/wav", audio: "A".repeat(200) }); if (r.status === 200) break; await new Promise((ok) => setTimeout(ok, 3000)); }
const it = store.items_, tv = (await post({ action: "view", code: m.code })).body.items; server.close(); server.closeAllConnections();
console.log(it.map((i) => `  [${i.kind}/${i.status}] ${i.topic ? `(${i.topic}) ${{ good: "근거", bad: "걱정" }[i.side] || "주장"}: ` : ""}${i.text}`).join("\n"));
const no = /않|안 |반대|폐지|말/, yes = (t) => /운동회/.test(t) && !no.test(t), side = (re, s) => it.some((i) => re.test(i.text) && i.side === s);
const checks = {
  "반대와 찬성이 다른 주장": it.some((i) => /운동회/.test(i.topic) && no.test(i.topic)) && it.some((i) => yes(i.topic)),
  "경쟁·교육 효과는 반대 주장의 근거": it.filter((i) => /경쟁|교육/.test(i.text)).every((i) => i.side === "good" && no.test(i.topic)) && side(/경쟁/, "good"),
  "업체는 찬성 주장의 근거": it.some((i) => /업체|좋아/.test(i.text) && i.side === "good" && yes(i.topic)),
  "미룬 것이 바로 TV 에, 한 번만": tv.filter((i) => /^다음에 이야기: .*운동회/.test(i.text)).length === 1 && it.filter((i) => /^다음에/.test(i.text)).length === 1, "하지 않은 주장을 지어내지 않음": !it.some((i) => /학예회/.test(i.topic) && no.test(i.topic)), "학예회 주장": it.some((i) => /희망/.test(i.topic)),
  "서운함은 걱정": side(/서운/, "bad"), "정하지 않은 것은 결정이 아님": !it.some((i) => i.kind === "decision" && !/^다음에 이야기/.test(i.text)),
};
for (const [k, ok] of Object.entries(checks)) console.log(ok ? "✔" : "✖", k);
if (Object.values(checks).includes(false)) process.exitCode = 1;
