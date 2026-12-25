// node --test tests/test_function.mjs
import test from "node:test";
import assert from "node:assert/strict";
import { createHandler, dropEcho, hideNames } from "../server/function.ts";
import { memoryStore } from "../dev_server.mjs";

const ORIGIN = "https://site.example";
function setup(aiImpl, heard = { speech: true, text: "앞에서 한 말" }) {
  const store = memoryStore(), calls = [];
  const h = createHandler({ store, origins: [ORIGIN], isTeacher: async (j) => j === "teacher", ai: async (i) => { if (i.audio) return JSON.stringify(heard); calls.push(i); return aiImpl(i, calls.length); } });
  const post = async (body, headers = {}) => {
    const r = await h(new Request("http://x/", { method: "POST", headers: { origin: ORIGIN, "content-type": "application/json", ...headers }, body: JSON.stringify(body) }));
    return { status: r.status, body: await r.json() };
  };
  return { store, calls, post };
}
const answer = (...items) => JSON.stringify({ items: items.map((i) => ({ who: "", due: "", replaces: 0, ...i })) });
const AUDIO = "A".repeat(200);
async function begin(aiImpl = () => answer(), heard) {
  const s = setup(aiImpl, heard);
  const { body: m } = await s.post({ action: "create", jwt: "teacher", title: "학예회", agendas: ["날짜", "장소"] });
  const host = (action, extra = {}) => s.post({ action, id: m.id, host: m.host, ...extra });
  const chunk = (seq, extra = {}) => host("chunk", { seq, agenda: 0, mime: "audio/webm;codecs=opus", audio: AUDIO, ...extra });
  const tv = async () => (await s.post({ action: "view", code: m.code })).body;
  return { ...s, m, host, chunk, tv };
}

test("교사만 회의를 만들고, 다른 사이트에서는 못 부른다", async () => {
  const { post } = setup(() => answer());
  assert.equal((await post({ action: "create", jwt: "x" })).status, 401);
  assert.equal((await post({ action: "create", jwt: "teacher" }, { origin: "https://evil.example" })).status, 403);
  const ok = await post({ action: "create", jwt: "teacher", title: "", agendas: [] });
  assert.match(ok.body.code, /^\d{6}$/);
});

test("의견은 바로 TV 에, 결정·할 일은 ✔ 뒤에만", async () => {
  const s = await begin(() => answer({ kind: "opinion", text: "6월이 좋다" }, { kind: "decision", text: "6월 5일로" }, { kind: "todo", text: "강당 예약", who: "김 선생님", due: "수요일" }));
  const st = (await s.chunk(0)).body;
  assert.deepEqual((await s.tv()).items.map((i) => i.kind), ["opinion"]);
  await s.host("item_set", { item: st.items.find((i) => i.kind === "todo").id, status: "shown" });
  const tv = await s.tv();
  assert.deepEqual(tv.items.map((i) => i.kind), ["opinion", "todo"]);
  assert.equal(tv.items[1].who, "김 선생님");
  assert.ok(!JSON.stringify(tv).includes(s.m.host) && !("code" in tv) && !("status" in tv.items[0]));
});

test("번호만 아는 사람은 고치지 못한다", async () => {
  const s = await begin();
  assert.equal((await s.post({ action: "state", id: s.m.id, host: s.m.code })).status, 404);
  assert.equal((await s.post({ action: "end", code: s.m.code })).status, 404);
});

test("같은 조각을 두 번 보내도 한 번만 정리한다", async () => {
  const s = await begin(() => answer({ kind: "opinion", text: "가" }));
  await s.chunk(0); const again = await s.chunk(0);
  assert.equal(again.status, 200); assert.equal(s.calls.length, 1); assert.equal(again.body.items.length, 1);
});

test("AI 가 실패하면 알리고, 다시 보내면 된다", async () => {
  const s = await begin((_, n) => { if (n === 1) throw new Error("503"); return answer({ kind: "opinion", text: "가" }); });
  assert.equal((await s.chunk(0)).status, 502);
  assert.equal((await s.chunk(0)).body.items.length, 1);
  const bad = await begin(() => "not json");
  assert.equal((await bad.chunk(0)).status, 502);
});

test("TV 에 있는 결정을 말로 고치면 바로 바뀌고, 되돌릴 거리를 폰에 준다", async () => {
  const s = await begin((_, n) => n === 1 ? answer({ kind: "decision", text: "6월 5일" }) : answer({ kind: "decision", text: "6월 12일", replaces: 1 }));
  const a = (await s.chunk(0)).body.items[0]; await s.host("item_set", { item: a.id, status: "shown" });
  const r = (await s.chunk(1)).body; assert.deepEqual(r.fixed, [{ id: a.id, kind: "decision", text: "6월 5일", by: "6월 12일" }]);
  assert.deepEqual((await s.tv()).items.map((i) => i.text), ["6월 12일"]);
});

test("아직 안 올린 결정을 고친 것은 ✔ 를 기다리고, ✔ 하면 앞 것이 내려간다", async () => {
  const s = await begin((_, n) => n === 1 ? answer({ kind: "decision", text: "6월 5일" }) : answer({ kind: "decision", text: "6월 12일", replaces: 1 }));
  await s.chunk(0); const r = (await s.chunk(1)).body; assert.equal(r.fixed, undefined);
  assert.equal((await s.tv()).items.length, 0);
  await s.host("item_set", { item: r.items[1].id, status: "shown" });
  assert.deepEqual((await s.host("state")).body.items.map((i) => i.text), ["6월 12일"]);
});

test("결정 안 됐다고 하면 내려가고, 아니라는 말이 없으면 그대로 둔다", async () => {
  const go = async (text) => {
    const s = await begin((_, n) => n === 1 ? answer({ kind: "decision", text: "6월 5일" }) : answer({ kind: "undo", text: "6월 5일", replaces: 1 }), { speech: true, text });
    const a = (await s.chunk(0)).body.items[0]; await s.host("item_set", { item: a.id, status: "shown" });
    const r = (await s.chunk(1)).body; return { r, tv: (await s.tv()).items.length, back: async () => { await s.host("item_set", { item: a.id, status: "shown" }); return (await s.tv()).items.length; } };
  };
  const x = await go("아니아니 결정 안 되었는데요"); assert.equal(x.tv, 0); assert.equal(x.r.fixed[0].text, "6월 5일"); assert.equal(await x.back(), 1);
  assert.equal((await go("좋습니다 그렇게 하죠")).tv, 1);
});

test("앞 조각 글과 이미 있는 항목을 AI 에게 알려 준다", async () => {
  const s = await begin(() => JSON.stringify({ items: [{ kind: "opinion", text: "이미 있는 의견" }] }));
  await s.chunk(0); await s.chunk(1);
  assert.match(s.calls[1].prompt, /앞 조각: 앞에서 한 말/); assert.match(s.calls[1].prompt, /1\. \[의견\] 이미 있는 의견/);
});

test("안건은 더하고 넘길 수 있지만 줄일 수 없다, 잘못된 조각은 거절", async () => {
  const s = await begin();
  assert.equal((await s.host("agenda_set", { agendas: ["날짜", "장소", "간식"], current: 2 })).body.current, 2);
  assert.equal((await s.host("agenda_set", { agendas: ["날짜"] })).status, 400);
  assert.equal((await s.host("agenda_set", { current: 9 })).status, 400);
  assert.equal((await s.chunk(0, { agenda: 7 })).status, 400);
  assert.equal((await s.chunk(0, { mime: "text/html" })).status, 400);
  assert.equal((await s.chunk(0, { audio: "A".repeat(4_000_001) })).status, 413);
});

test("번호 맞히기를 막되 맞는 요청은 세지 않는다", async () => {
  const s = await begin();
  for (let i = 0; i < 100; i++) assert.equal((await s.post({ action: "view", code: s.m.code })).status, 200);
  for (let i = 0; i < 30; i++) await s.post({ action: "view", code: "000000" });
  assert.equal((await s.post({ action: "view", code: s.m.code })).status, 429);
});

test("말소리가 없는 조각은 정리하지 않는다", async () => {
  const s = await begin(() => answer({ kind: "opinion", text: "지어낸 말" }), { speech: false, text: "그럼 확정하겠습니다" });
  assert.equal((await s.chunk(0)).body.items.length, 0); assert.equal(s.calls.length, 0);
});

test("누구인지 알 수 없는 담당은 비운다", async () => {
  const s = await begin(() => answer({ kind: "todo", text: "가", who: "본인" }, { kind: "todo", text: "나", who: "선생님" }, { kind: "todo", text: "다", who: "보건 선생님" }));
  assert.deepEqual((await s.chunk(0)).body.items.map((i) => i.who), ["", "", "보건 선생님"]);
});

test("받아쓰기 지시문을 들린 말처럼 적은 문장은 버린다", () => {
  assert.equal(dropEcho("녹음을 듣고 답한다"), "");
  assert.equal(dropEcho("speech 사람 말소리가 실제로 들리면 true 조용하거나 소음뿐이면 false. 회의를 시작하겠습니다. 6월 5일은 어때요?"), "회의를 시작하겠습니다. 6월 5일은 어때요?");
});

test("폰에는 방금 들은 말이, TV 에는 정리한 때만 간다", async () => {
  const s = await begin();
  const st = (await s.chunk(0)).body; assert.equal(st.heard[0].text, "앞에서 한 말");
  const tv = await s.tv(); assert.ok(tv.last); assert.ok(!JSON.stringify(tv).includes("앞에서 한 말"));
});

test("주장에 근거·걱정이 딸리고, 같은 주장은 한 번만, 미룬 것은 바로 뜬다", async () => {
  const s = await begin((_, n) => n === 1
    ? answer({ kind: "opinion", claim: "과학관 가기", side: "claim", text: "과학관이 좋다" }, { kind: "opinion", claim: "과학관 가기", side: "worry", text: "버스로 1시간 30분" }, { kind: "opinion", claim: "", side: "claim", text: "그냥 의견" }, { kind: "decision", claim: "과학관", side: "reason", text: "장소는 과학관" })
    : answer({ kind: "opinion", claim: "과학관 가기", side: "claim", text: "과학관" }, { kind: "later", claim: "", side: "claim", text: "운동회를 할지" }, { kind: "opinion", claim: "아무도 안 한 주장", side: "worry", text: "힘들었음" }), { speech: true, text: "운동회는 다음에 이야기하죠" });
  const none = await begin(() => answer({ kind: "later", claim: "", side: "claim", text: "점심 메뉴" }), { speech: true, text: "점심은 뭐 먹을까요" });
  assert.equal((await none.chunk(0)).body.items.length, 0);
  assert.deepEqual((await s.chunk(0)).body.items.map((i) => [i.topic, i.side, i.text]), [["과학관 가기", "", "과학관 가기"], ["과학관 가기", "bad", "버스로 1시간 30분"], ["", "", "그냥 의견"], ["", "", "장소는 과학관"]]);
  await s.chunk(1);
  assert.deepEqual((await s.tv()).items.map((i) => i.text), ["과학관 가기", "버스로 1시간 30분", "그냥 의견", "다음에 이야기: 운동회를 할지", "힘들었음"]);
  assert.equal((await s.tv()).items[4].topic, "");
});

test("자막은 진행자만 보내고, 번호로 볼 수 있고, 멎거나 끝나면 내려간다", async () => {
  const s = await begin(), live = async () => (await s.post({ action: "live", code: s.m.code })).body.text;
  assert.equal((await s.tv()).live, false);
  assert.equal((await s.post({ action: "live_set", id: s.m.id, host: "x", text: "가짜" })).status, 404);
  assert.equal((await s.host("live_set", { text: "지금 하는 말" })).status, 200);
  assert.equal(await live(), "지금 하는 말"); assert.equal((await s.tv()).live, true);
  s.store.meetings[0].live_at = new Date(Date.now() - 9000).toISOString();
  assert.equal(await live(), ""); assert.equal((await s.tv()).live, true);
  await s.host("live_set", { off: true }); assert.equal((await s.tv()).live, false);
  await s.host("live_set", { text: "끝" }); await s.host("end");
  assert.equal(await live(), ""); assert.equal((await s.tv()).live, false);
  assert.equal((await s.post({ action: "live_key", id: s.m.id, host: "x" })).status, 404);
  assert.equal((await s.host("live_key")).status, 501);
});

test("학생 이름은 '학생'으로 바꾸고 선생님 이름은 남긴다", () => {
  const h = hideNames(["김민수", "지훈이", "정하늘"], "3반 김민수가 그랬고 지훈이는 정하늘 선생님이 본다");
  assert.equal(h("3반 김민수 앞자리 배치"), "3반 학생 앞자리 배치"); assert.equal(h("민수가 멀미"), "학생이 멀미");
  assert.equal(h("지훈이 도시락 따로"), "학생 도시락 따로"); assert.equal(h("지훈이는 알레르기"), "학생은 알레르기");
  assert.equal(h("김민수 학생 자리"), "학생 자리"); assert.equal(h("정하늘 선생님"), "정하늘 선생님");
  assert.equal(hideNames([], "")("그대로"), "그대로"); assert.equal(hideNames(["(.*)"], "")("그대로"), "그대로");
});
