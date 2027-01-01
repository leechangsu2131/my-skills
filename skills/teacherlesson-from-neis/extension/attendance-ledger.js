// 월별 출결부(일일출결관리) 읽기와, 읽은 것을 attendance-compare.js 가 쓰는 attendanceLedger 로 다듬는 함수.
// 읽기 순서는 classmanage-semester-grading/scripts/neis_grading.py 의 att_month·reopen_att 를 옮겨 고친 것이다.
// 나이스에 저장하거나 출결 칸을 누르지 않는다. 팝업·background(importScripts)·Node 시험에서 불러온다.
(function (root) {
    "use strict";

    // 나이스 화면 안(MAIN world)에 그대로 넣는 함수라 바깥 이름을 하나도 쓰지 않는다.
    async function readAttendanceLedgerOnNeis({ month }) {
        const APP_ID = "edu/sw/els/srg/aa/els_srgaa01_m02";
        const MENU_ID = "AMELS40057";
        const TAB_TITLE = "출결관리";
        const NAME_COLUMNS = ["stuFlnm", "stdntNm", "flnm"];
        const fail = (error) => ({ ok: false, error });
        const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
        const clean = (value) => String(value ?? "").trim();
        const matched = /^(\d{4})-(0[1-9]|1[0-2])$/.exec(month || "");
        if (!matched) return fail("가져올 달을 선택해 주세요.");
        const [, year, mm] = matched;
        const platform = window.cpr?.core?.Platform?.INSTANCE;
        if (!platform) return fail("NEIS 업무 화면이 열려 있지 않습니다.");

        const running = () => platform.getAllRunningAppInstances();
        const openApps = () => running().filter((instance) => instance?.app?.id === APP_ID);
        const alertApps = () => running().filter((instance) => /app\/cmn\/(alert|confirm)/.test(String(instance?.app?.id || "")));
        const alertsBefore = new Set(alertApps());
        const controlsOf = (instance) => {
            try { return instance.getContainer().getAllRecursiveChildren(); } catch (_) { return []; }
        };
        const newAlerts = () => alertApps().filter((instance) => !alertsBefore.has(instance)).map((instance) => ({
            instance,
            message: controlsOf(instance)
                .filter((control) => ["output", "textarea", "htmlsnippet"].includes(control?.type))
                .map((control) => clean(control.value ?? control.text)).join(" ").trim(),
        })).filter((alert) => alert.message);
        // 새로 뜬 '알림'만 닫는다. '확인/취소' 창은 누르지 않는다.
        const closeAlert = (alert) => {
            if (!/app\/cmn\/alert/.test(alert.instance.app.id)) return;
            controlsOf(alert.instance).find((control) => control?.id === "btnConfirm" || control?.id === "btnOk" || clean(control?.value) === "확인")?.click?.();
        };
        const isPermissionError = (message) => /자료권한|CM000/.test(message);

        const index = () => running().find((instance) => instance?.app?.id === "app/com/main/Index");
        async function closeTab() {
            const app = openApps()[0];
            if (!app) return;
            let unsaved = false;
            try {
                unsaved = (app.getAllDataControls?.() || []).some((data) => data?.getRowCount && data.isModified?.() === true);
            } catch (_) { unsaved = true; }
            if (unsaved) throw new Error("출결관리에 저장하지 않은 것이 있어 닫지 않고 멈췄어요. 저장하거나 되돌린 뒤 다시 조회해 주세요.");
            const tabs = index()?.lookup?.("mdiCn");
            const item = tabs?.getTabItems?.().find((tab) => clean(tab.text) === TAB_TITLE);
            if (!item) throw new Error("출결관리 탭을 닫지 못했어요. 탭을 직접 닫고 다시 조회해 주세요.");
            tabs.removeTabItem(item);
            await sleep(1200);
            if (openApps().length) throw new Error("출결관리 탭이 닫히지 않았어요. 탭을 직접 닫고 다시 조회해 주세요.");
        }
        async function openTab() {
            const main = index();
            if (typeof main?.callAppMethod !== "function") throw new Error("출결관리 화면을 열지 못했어요.");
            const opening = main.callAppMethod("doOpenMenuToMdi", [MENU_ID]);
            if (opening && typeof opening.catch === "function") opening.catch(() => { });
            for (let attempt = 0; attempt < 40; attempt += 1) {
                if (openApps().length) {
                    await sleep(2500);
                    return openApps()[0];
                }
                await sleep(250);
            }
            throw new Error("출결관리 화면을 열지 못했어요(담임 권한을 확인해 주세요).");
        }

        // 한 번 읽는다. 자료권한 알림이면 { retry: true }.
        async function readOnce(app) {
            const [combo, button, rows, finish, events, search] = ["cmbMm", "btnSelect", "dsSelectMonthAtted", "dmFinInfo", "dsSelectmonthEventd", "dmSearch"]
                .map((id) => app.lookup(id));
            if (!combo?.selectItemByValue || !button?.click || !rows?.clear || !finish?.setValue || !events?.clear || !search?.getValue) {
                throw new Error("출결관리 화면의 조회 칸을 찾지 못했어요.");
            }
            const searched = (key) => { try { return clean(search.getValue(key)); } catch (_) { return ""; } };
            const schoolYear = String(Number(mm) >= 3 ? Number(year) : Number(year) - 1);
            if (searched("ayr") && searched("ayr") !== schoolYear) {
                throw new Error(`출결관리의 학년도(${searched("ayr")})에는 ${year}년 ${Number(mm)}월이 없어요.`);
            }
            const classKey = () => `${searched("grd")}|${searched("clsCd")}`;
            const stopIfAlert = () => {
                const alert = newAlerts()[0];
                if (!alert) return false;
                closeAlert(alert);
                if (isPermissionError(alert.message)) return true;
                throw new Error(`출결부 조회 알림: ${alert.message.slice(0, 120)}`);
            };
            if (stopIfAlert()) return { retry: true };

            combo.selectItemByValue(mm, true);
            await sleep(500);
            const classBefore = classKey();
            // 앞 달 자료가 남으면 그것을 읽게 된다. 비운 것을 확인한 뒤에 조회한다.
            rows.clear();
            events.clear();
            finish.setValue("atteFinYn", "");
            if (rows.getRowCount() > 0) throw new Error("앞에 조회한 출결 자료를 비우지 못해 멈췄어요.");
            button.click();
            let filled = false;
            for (let attempt = 0; attempt < 60 && !filled; attempt += 1) {
                await sleep(300);
                if (stopIfAlert()) return { retry: true };
                filled = rows.getRowCount() > 0 && Boolean(clean(finish.getValue("atteFinYn")));
            }
            if (!filled) throw new Error(`${Number(mm)}월 출결부 조회가 끝나지 않았어요.`);
            await sleep(1000);
            if (stopIfAlert()) return { retry: true };

            const resultMonth = searched("ocrnMm").replace(/\D/g, "").slice(-2).padStart(2, "0");
            if (clean(combo.value) !== mm || resultMonth !== mm) {
                throw new Error(`고른 달(${Number(mm)}월)과 조회된 달이 달라 저장하지 않았어요.`);
            }
            if (classKey() !== classBefore) throw new Error("조회하는 동안 반이 바뀌어 저장하지 않았어요.");

            const holidays = [];
            for (let row = 0; row < events.getRowCount(); row += 1) {
                const day = clean(events.getValue(row, "shfYmd")).replace(/\D/g, "");
                if (day.length !== 8) continue;
                if (day.slice(0, 6) !== `${year}${mm}`) throw new Error("학사일정이 다른 달 것이라 저장하지 않았어요.");
                // 0 은 개학식처럼 수업하는 행사, 그 밖은 공휴일·휴업일
                if (clean(events.getValue(row, "ddcDdScCd")) !== "0") holidays.push(`${year}-${mm}-${day.slice(6)}`);
            }

            const read = (row, column) => { try { return clean(rows.getValue(row, column)); } catch (_) { return ""; } };
            const nameColumn = NAME_COLUMNS.find((column) => read(0, column));
            if (!nameColumn) throw new Error("출결부에서 학생 이름 칸을 찾지 못해 저장하지 않았어요.");
            const lastDay = new Date(Number(year), Number(mm), 0).getDate();
            const students = [];
            for (let row = 0; row < rows.getRowCount(); row += 1) {
                const days = {};
                for (let day = 1; day <= lastDay; day += 1) {
                    const symbol = read(row, `chulgyul${day}`); // 모르는 기호도 그대로 넘긴다
                    if (symbol) days[`${year}-${mm}-${String(day).padStart(2, "0")}`] = symbol;
                }
                const number = read(row, "chgClsNo");
                const student = read(row, nameColumn);
                if (!number || !student) {
                    if (Object.keys(days).length) throw new Error("출결부에 번호나 이름이 빈 줄이 있어 저장하지 않았어요.");
                    continue;
                }
                students.push({ number, student, days });
            }
            const closed = clean(finish.getValue("atteFinYn")) === "Y";
            return { ledger: { month, students, holidays: [...new Set(holidays)], closed } };
        }

        try {
            if (openApps().length > 1) return fail("출결관리 화면이 여러 개 열려 있어요. 하나만 남겨 주세요.");
            // 신청서 화면을 연 뒤의 옛 출결관리 탭은 [CM000] 을 낸다. 닫고 새로 연다.
            await closeTab();
            let result = await readOnce(await openTab());
            if (result.retry) {
                await closeTab();
                result = await readOnce(await openTab());
            }
            if (result.retry) return fail("출결관리에서 '자료권한' 알림이 계속 나와요. 나이스를 다시 로그인한 뒤 조회해 주세요.");
            return { ok: true, ledger: result.ledger };
        } catch (error) {
            return fail(error?.message || "출결부를 읽지 못했어요.");
        }
    }

    // 읽은 값 가운데 비교에 필요한 칸만 남긴다. 모양이 이상하면 null.
    function buildAttendanceLedger(raw) {
        const month = String(raw?.month || "");
        if (!/^\d{4}-(0[1-9]|1[0-2])$/.test(month) || !Array.isArray(raw.students)) return null;
        const inMonth = (day) => new RegExp(`^${month}-\\d{2}$`).test(day);
        const students = raw.students.slice(0, 200).flatMap((item) => {
            const number = String(item?.number ?? "").trim();
            const student = String(item?.student ?? "").trim().slice(0, 50);
            if (!/^\d{1,3}$/.test(number) || !student) return [];
            const days = {};
            for (const [day, symbol] of Object.entries(item.days || {})) {
                const mark = String(symbol ?? "").trim().slice(0, 10);
                if (inMonth(day) && mark) days[day] = mark;
            }
            return [{ number: String(Number(number)), student, class_name: "", days }];
        });
        if (!students.length) return null;
        const holidays = (Array.isArray(raw.holidays) ? raw.holidays : []).filter((day) => typeof day === "string" && inMonth(day));
        return { month, students, holidays, closed: raw.closed === true };
    }

    // 출결부의 학생과 신청서의 학생을 번호+이름으로 잇는다. compareAttendance 는 이름+반으로 맞추므로
    // 이어진 둘의 class_name 을 같게 만든다(applicationLists 안의 객체를 고친다).
    function linkAttendanceLedger(ledger, applicationLists) {
        const applications = applicationLists.flat().filter((app) => app && app.number && app.student);
        const nameByNumber = new Map(ledger.students.map((entry) => [entry.number, entry.student]));
        const same = applications.filter((app) => nameByNumber.get(app.number) === app.student).length;
        const different = applications.filter((app) => nameByNumber.has(app.number) && nameByNumber.get(app.number) !== app.student).length;
        if (!same && different) return { error: "신청서와 출결부의 번호·이름이 맞지 않아요. 다른 반일 수 있어 저장하지 않았어요." };

        const nameCount = new Map();
        for (const entry of ledger.students) nameCount.set(entry.student, (nameCount.get(entry.student) || 0) + 1);
        const students = ledger.students.map((entry) => {
            const mine = applications.filter((app) => app.number === entry.number && app.student === entry.student);
            const suffix = `${entry.number}번`;
            let label = mine.map((app) => String(app.class_name || "").replace(new RegExp(`(^| )${suffix}$`), "")).find(Boolean) || "";
            // 반이 비었거나 같은 이름이 둘이면 번호를 붙여 이름만으로 맞춰지지 않게 한다.
            if (!label || nameCount.get(entry.student) > 1) label = [label, suffix].filter(Boolean).join(" ");
            for (const app of mine) app.class_name = label;
            return { ...entry, class_name: label };
        });
        return { ledger: { ...ledger, students } };
    }

    const api = { readAttendanceLedgerOnNeis, buildAttendanceLedger, linkAttendanceLedger };
    if (typeof module !== "undefined" && module.exports) module.exports = api;
    else Object.assign(root, api);
})(typeof globalThis !== "undefined" ? globalThis : this);
