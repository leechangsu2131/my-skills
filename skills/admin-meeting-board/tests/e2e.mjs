// 크롬에 녹음 파일을 마이크처럼 넣어 폰 화면 → 서버 → TV 화면을 통째로 본다. 1분쯤 걸린다.
//   node tests/e2e.mjs real <회의.wav> <사진 폴더>   진짜 Gemini
//   node tests/e2e.mjs fault <회의.wav> <사진 폴더>  가짜 AI + 인터넷 끊김·새로 고침·둘째 폰
// playwright 는 옆 저장소 HomePage/e2e 에 깔린 것을 쓴다(다른 곳이면 PLAYWRIGHT_DIR).
import { createRequire } from "node:module";
import path from "node:path";
import assert from "node:assert/strict";
import { fileURLToPath } from "node:url";
import { startServer, geminiFromEnv, liveFromEnv } from "../dev_server.mjs";

const here = path.dirname(fileURLToPath(import.meta.url));
const { chromium } = createRequire(path.join(process.env.PLAYWRIGHT_DIR || path.resolve(here, "../../../../HomePage/e2e"), "x.js"))("playwright");
const [, , mode, wav, shots] = process.argv;
let n = 0, keys = 0;
const fake = async (i) => i.audio ? JSON.stringify({ speech: true, text: "시험 말" }) : JSON.stringify({ items: [{ kind: "opinion", text: `의견 ${++n}`, who: "", due: "", replaces: 0 }, { kind: "decision", text: `결정 ${n}`, who: "", due: "", replaces: 0 }] });
const { server, url, store } = await startServer({ ai: mode === "real" ? geminiFromEnv() : fake, liveKey: mode === "real" ? async () => { keys++; return liveFromEnv()(); } : undefined });
const browser = await chromium.launch({ channel: "chrome", args: ["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream", `--use-file-for-fake-audio-capture=${path.resolve(wav)}%noloop`] });
const errors = [];
const open = async (ctx, to) => { const p = await ctx.newPage(); p.on("pageerror", (e) => errors.push(e.message)); p.on("dialog", (d) => d.accept()); await p.goto(url + to); return p; };
const shot = (p, name) => p.screenshot({ path: path.join(shots, `${mode}-${name}.png`) });
const until = async (what, fn, ms = 20000) => { const t = Date.now(); while (Date.now() - t < ms) { if (await fn()) return; await new Promise((ok) => setTimeout(ok, 200)); } throw new Error("기다리다 끝남: " + what); };
try {
  const phoneCtx = await browser.newContext({ viewport: { width: 390, height: 800 }, isMobile: true, hasTouch: true, permissions: ["microphone"], acceptDownloads: true });
  const tvCtx = await browser.newContext({ viewport: { width: 1280, height: 720 } });
  await phoneCtx.addInitScript(() => { window.MT_LIVE_MAX_MS = 12000; }); // 10분 한도를 12초로 줄여 바꿔 잇기까지 본다
  const phone = await open(phoneCtx, "/"); await shot(phone, "1-start");
  await phone.fill("#title", "학예회 준비 회의"); await phone.fill("#agendas", "날짜와 준비\n무대 순서"); await phone.click("#go");
  await phone.waitForSelector("#meet:not(.hidden)");
  const code = (await phone.textContent("#code")).replace(/\D/g, "");
  const tv = await open(tvCtx, "/tv.html"); await tv.fill("#code", code); await tv.click("button"); await tv.waitForSelector("#board:not(.hidden)");
  await phone.click("#toggle"); await until("녹음 시작", async () => (await phone.textContent("#rec")).includes("녹음 중"), 5000);
  const done = () => [...store.chunks.values()].filter((c) => c.done).sort((a, b) => a.seq - b.seq);

  if (mode === "real") {
    await until("폰 자막", async () => /운동회/.test(await phone.textContent("#live")), 15000); const t = Date.now(); await shot(phone, "2-live");
    await until("TV 자막", async () => /운동회/.test(await tv.textContent("#foot")), 8000); console.log("자막이 뜬 때:", await phone.textContent("#rec"), "TV 는 그 뒤", Date.now() - t, "ms"); await shot(tv, "2-live-tv");
    await phone.click("#cap"); await until("TV 자막 끔", async () => !(await tv.getAttribute("#foot", "class") || "").includes("say"), 8000);
    await phone.waitForTimeout(1500); assert.ok(!/운동회/.test(await tv.textContent("#foot"))); assert.ok(await phone.isVisible("#live"), "폰 자막은 남아야 함");
    await phone.click("#cap"); await until("TV 자막 다시 켬", async () => (await tv.getAttribute("#foot", "class") || "").includes("say"), 8000);
    await until("첫 조각", () => done().length >= 1, 50000); console.log("첫 조각이 정리된 때:", await phone.textContent("#rec"));
    await until("소리 끝", async () => /0:4[6-9]|0:5/.test(await phone.textContent("#rec")), 40000);
    await phone.click("#toggle"); await until("남은 조각", async () => done().length >= 2 && (await phone.textContent("#note")) === "", 30000);
    console.log("자막 연결", keys, "번"); assert.ok(keys >= 3, "자막을 바꿔 잇지 않음"); await until("자막 내림", async () => !(await phone.isVisible("#live")));
    console.log("받아쓴 글:\n " + done().map((c) => c.transcript).join("\n / "));
    console.log("항목:\n " + store.items_.map((i) => `[${i.kind}/${i.status}] ${i.text} | ${i.who} | ${i.due}`).join("\n "));
    await shot(phone, "2-check"); assert.equal(await tv.locator("#cTodo li:not(.empty)").count(), 0);
    if (await phone.isVisible("#allOk")) await phone.click("#allOk"); else await phone.click("#check .main");
    await until("TV 할 일", async () => await tv.locator("#cTodo li:not(.empty)").count() >= 1); await shot(tv, "3-tv");
    await phone.click("#more"); await phone.click('#menu [value="end"]'); await phone.waitForSelector("#done:not(.hidden)"); await shot(phone, "4-done");
    await until("TV 마침", async () => (await tv.textContent("#agenda")).includes("오늘 정한")); await shot(tv, "5-tv-end");
    const [dl] = await Promise.all([phone.waitForEvent("download"), phone.click("#save")]); await dl.saveAs(path.join(shots, "original.webm")); console.log("원본:", dl.suggestedFilename());
  } else {
    await phone.waitForTimeout(3000); await phoneCtx.setOffline(true); await until("와이파이 안내", async () => /와이파이만 다시 켜 주세요.*모아 두고/.test(await phone.textContent("#note")), 5000);
    await phone.click("#next"); await phone.waitForTimeout(500);
    await phone.click("#toggle"); await until("폰에 보관", async () => (await phone.textContent("#note")).includes("모아 두고"), 20000); await shot(phone, "1-offline");
    assert.equal(done().length, 0);
    await phoneCtx.setOffline(false); await phone.reload(); await phone.click("#resume");
    await until("방금 들은 말", async () => (await phone.textContent("#heard")).includes("시험 말"));
    await until("이어 보내기", () => done().length === 1); await until("확인 카드", async () => await phone.locator("#check .card").count() === 1); assert.equal(store.meetings[0].current, 0);
    assert.equal(await tv.locator("#cDecision li:not(.empty)").count(), 0);
    await phone.click('#check button:has-text("고치기")'); await phone.fill("#eText", "<b>고친 결정</b>"); await phone.click("#eSave");
    await until("TV 결정", async () => (await tv.textContent("#cDecision")).includes("<b>고친 결정</b>"));
    await phone.selectOption("#addKind", "todo"); await phone.fill("#addText", "현수막 만들기"); await phone.click("#add .main"); await phone.fill("#eDue", "금요일까지"); await phone.click("#eSave");
    await until("담당 없음 표시", async () => (await tv.textContent("#cTodo")).includes("담당 없음금요일까지") && !(await tv.textContent("#cTodo")).includes("까지까지"));
    const me = await phone.evaluate(() => JSON.parse(localStorage.mt_me));
    const second = await open(await browser.newContext({ viewport: { width: 390, height: 800 } }), `/#m=${me.id}.${me.host}`);
    await second.waitForSelector("#meet:not(.hidden)"); await second.click("#next");
    await until("둘째 폰이 넘긴 안건", async () => (await phone.textContent("#agendaName")) === "무대 순서" && (await tv.textContent("#agenda")).includes("무대 순서"));
    await phone.click("#toggle"); await phone.waitForTimeout(1500);
    const hide = (v) => phone.evaluate((h) => { Object.defineProperty(document, "visibilityState", { configurable: true, get: () => h ? "hidden" : "visible" }); document.dispatchEvent(new Event("visibilitychange")); }, v);
    await hide(true); await phone.waitForTimeout(5500); await hide(false);
    await until("다른 화면 다녀옴 알림", async () => (await phone.textContent("#alarm")).includes("멈췄을 수 있어요") && (await phone.textContent("#rec")).includes("녹음 중"));
    await phone.click("#again"); await until("알림 닫힘", async () => !(await phone.isVisible("#alarm")));
    await phone.waitForTimeout(500); // 녹음 중 마이크를 빼앗긴 상황
    await phone.evaluate(() => { const g = MediaStreamTrack.prototype; Object.defineProperty(g, "readyState", { get: () => "ended" }); });
    await until("끊김 알림", async () => await phone.isVisible("#alarm")); await shot(phone, "2-alarm");
    for (let i = 0; i < 9; i++) await store.addItems([{ meeting_id: me.id, agenda: 1, kind: i % 3 ? "todo" : "opinion", text: `글씨가 넘칠 만큼 조금 길게 적은 할 일 내용 ${i}`, who: "김 선생님", due: "다음 주 수요일", status: "shown", source: "manual", replaces: null }]);
    await until("TV 많은 항목", async () => await tv.locator("#cTodo li").count() === 6); await shot(tv, "3-tv-many");
    assert.ok(await tv.evaluate(() => { const u = document.querySelector("#cTodo .list"); return u.scrollHeight <= u.clientHeight + 2; }), "TV 할 일이 잘림");
    assert.ok(await tv.locator("#cOpinion li").count() >= 1);
    const bad = await open(tvCtx, "/tv.html?c=000000"); await until("없는 번호", async () => (await bad.textContent("#msg")).includes("없어요"));
  }
  const wide = await phone.evaluate(() => document.documentElement.scrollWidth - innerWidth); assert.ok(wide <= 0, `폰 화면이 옆으로 ${wide}px 넘침`);
  assert.deepEqual(errors, []); console.log(mode, "통과");
} catch (e) { console.log(mode, "실패:", e.message, errors); process.exitCode = 1; }
finally { await browser.close(); server.close(); server.closeAllConnections(); }
