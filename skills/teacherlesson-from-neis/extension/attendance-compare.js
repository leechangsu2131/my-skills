// 신청서(결석 신고·체험학습·지각·조퇴)와 월별 출결부 기호를 날짜·학생별로 맞춰 보는 순수 함수.
// 화면(DOM)이나 chrome API 를 쓰지 않으며, 브라우저 전역 함수와 Node 시험(module.exports) 둘 다 지원한다.
// 지각·조퇴·결과 기호는 아직 확인하지 않았으므로 아래 네 가지 결석 기호가 아닌 표시는 모두 '모르는 기호'로 알린다.

const ATTENDANCE_SYMBOLS = {
    "♡": "질병결석",
    "♥": "미인정결석",
    "▲": "기타결석",
    "△": "출석인정결석",
};

const ABSENCE_KIND_KEYWORDS = [
    ["출석인정", "출석인정결석"],
    ["질병", "질병결석"],
    ["미인정", "미인정결석"],
    ["기타", "기타결석"],
];

const EXCLUDED_STATUS_PATTERN = /반려|취소|회수/;
const APPROVED_STATUSES = new Set(["완결", "결재완료"]);
const REGISTERABLE_TYPES = new Set(["결석 신고", "체험학습"]);
const DAY_MS = 24 * 60 * 60 * 1000;

function trimText(value) {
    return String(value ?? "").trim();
}

function parseIsoDateUtc(value) {
    const text = trimText(value);
    const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(text);
    if (!match) return null;
    const year = Number(match[1]);
    const month = Number(match[2]);
    const day = Number(match[3]);
    const utcMs = Date.UTC(year, month - 1, day);
    const check = new Date(utcMs);
    if (
        check.getUTCFullYear() !== year
        || check.getUTCMonth() !== month - 1
        || check.getUTCDate() !== day
    ) {
        return null;
    }
    return { text, year, month, day, utcMs };
}

function formatIsoDateUtc(utcMs) {
    const date = new Date(utcMs);
    const year = String(date.getUTCFullYear()).padStart(4, "0");
    const month = String(date.getUTCMonth() + 1).padStart(2, "0");
    const day = String(date.getUTCDate()).padStart(2, "0");
    return `${year}-${month}-${day}`;
}

function parseMonthRange(monthValue) {
    const text = trimText(monthValue);
    const match = /^(\d{4})-(\d{2})$/.exec(text);
    if (!match) return null;
    const year = Number(match[1]);
    const month = Number(match[2]);
    if (month < 1 || month > 12) return null;
    const startMs = Date.UTC(year, month - 1, 1);
    const endMs = Date.UTC(year, month, 0);
    return { month: text, startMs, endMs };
}

function isWeekendUtc(utcMs) {
    const day = new Date(utcMs).getUTCDay();
    return day === 0 || day === 6;
}

function isExcludedStatus(app) {
    const status = trimText(app?.status);
    const approvalStatus = trimText(app?.approval_status);
    return EXCLUDED_STATUS_PATTERN.test(status) || EXCLUDED_STATUS_PATTERN.test(approvalStatus);
}

function isApprovedStatus(app) {
    const approvalStatus = trimText(app?.approval_status).replace(/\s+/g, "");
    return APPROVED_STATUSES.has(approvalStatus);
}

function expectedKindForApplication(appType, kindText) {
    if (appType === "체험학습") return "출석인정결석";
    if (appType !== "결석 신고") return "";
    const text = trimText(kindText);
    if (!text) return "";
    const matches = [];
    for (const [keyword, expected] of ABSENCE_KIND_KEYWORDS) {
        if (text.includes(keyword)) matches.push(expected);
    }
    return matches.length === 1 ? matches[0] : "";
}

function compareAttendance({ month, applications = [], ledger = [], holidays = [], closed = false } = {}) {
    const isClosed = Boolean(closed);
    const range = parseMonthRange(month);
    if (!range) return { matched: 0, rows: [], closed: isClosed };

    const holidaySet = new Set();
    if (holidays && typeof holidays[Symbol.iterator] === "function") {
        for (const item of holidays) {
            const parsed = parseIsoDateUtc(item);
            if (parsed) holidaySet.add(parsed.text);
        }
    }

    const ledgerEntries = (Array.isArray(ledger) ? ledger : []).map((entry, index) => ({
        index,
        student: trimText(entry?.student),
        class_name: trimText(entry?.class_name),
        days: entry?.days && typeof entry.days === "object" ? entry.days : {},
    }));

    const ledgerByName = new Map();
    const ledgerByExactKey = new Map();
    for (const entry of ledgerEntries) {
        if (!entry.student) continue;
        if (!ledgerByName.has(entry.student)) ledgerByName.set(entry.student, []);
        ledgerByName.get(entry.student).push(entry);
        const exactKey = `${entry.student}\0${entry.class_name}`;
        if (!ledgerByExactKey.has(exactKey)) ledgerByExactKey.set(exactKey, []);
        ledgerByExactKey.get(exactKey).push(entry);
    }

    const validApps = (Array.isArray(applications) ? applications : [])
        .filter((app) => app && !isExcludedStatus(app))
        .map((app) => ({
            student: trimText(app.student),
            class_name: trimText(app.class_name),
            date: trimText(app.date),
            end_date: trimText(app.end_date) || trimText(app.date),
            kind: trimText(app.kind),
            application_type: trimText(app.application_type),
            approved: isApprovedStatus(app),
        }))
        .filter((app) => app.student);

    const appClassesByName = new Map();
    for (const app of validApps) {
        if (!appClassesByName.has(app.student)) appClassesByName.set(app.student, new Set());
        if (app.class_name) appClassesByName.get(app.student).add(app.class_name);
    }

    function matchLedgerEntry(app) {
        const sameName = ledgerByName.get(app.student) || [];
        if (!sameName.length) return null;

        if (app.class_name) {
            const exact = ledgerByExactKey.get(`${app.student}\0${app.class_name}`) || [];
            if (exact.length === 1) return exact[0];
            if (exact.length > 1) return null;

            // 출결부 쪽 반만 비어 있을 때는 양쪽 자료에서 이름이 하나뿐일 때만 맞춘다.
            if (sameName.length === 1 && sameName[0].class_name === "") {
                const appClasses = appClassesByName.get(app.student);
                if (appClasses && appClasses.size === 1) return sameName[0];
            }
            return null;
        }

        // 신청서 쪽 반이 비어 있을 때는 출결부에서 이름이 하나뿐이고 다른 반 신청이 없을 때만 맞춘다.
        if (sameName.length === 1) {
            const entry = sameName[0];
            const appClasses = appClassesByName.get(app.student);
            if (!appClasses || appClasses.size === 0) return entry;
            if (entry.class_name && appClasses.size === 1 && appClasses.has(entry.class_name)) return entry;
        }
        return null;
    }

    const rows = [];
    let matched = 0;
    const groupedByLedgerDay = new Map();
    const handledLedgerDays = new Set();

    for (const app of validApps) {
        const start = parseIsoDateUtc(app.date);
        const end = parseIsoDateUtc(app.end_date);
        if (!start || !end || start.utcMs > end.utcMs) continue;

        const loopStart = Math.max(start.utcMs, range.startMs);
        const loopEnd = Math.min(end.utcMs, range.endMs);
        if (loopStart > loopEnd) continue;

        const ledgerEntry = matchLedgerEntry(app);
        for (let utcMs = loopStart; utcMs <= loopEnd; utcMs += DAY_MS) {
            if (isWeekendUtc(utcMs)) continue;
            const dateStr = formatIsoDateUtc(utcMs);
            if (holidaySet.has(dateStr)) continue;

            if (!ledgerEntry) {
                rows.push({
                    date: dateStr,
                    student: app.student,
                    class_name: app.class_name,
                    result: "학생을 못 찾음",
                    expected: expectedKindForApplication(app.application_type, app.kind),
                    symbol: "",
                    application_type: app.application_type,
                    approved: app.approved,
                    can_register: false,
                });
                continue;
            }

            const key = `${ledgerEntry.index}|${dateStr}`;
            handledLedgerDays.add(key);
            if (!groupedByLedgerDay.has(key)) {
                groupedByLedgerDay.set(key, { entry: ledgerEntry, date: dateStr, apps: [] });
            }
            groupedByLedgerDay.get(key).apps.push(app);
        }
    }

    for (const group of groupedByLedgerDay.values()) {
        const { entry, date, apps } = group;
        const symbol = trimText(entry.days[date]);
        const isEmpty = symbol === "";
        const symbolKind = isEmpty ? "" : (ATTENDANCE_SYMBOLS[symbol] || null);

        if (apps.length > 1) {
            const types = [...new Set(apps.map((item) => item.application_type).filter(Boolean))].join(" · ");
            const className = apps.find((item) => item.class_name)?.class_name || entry.class_name;
            rows.push({
                date,
                student: entry.student,
                class_name: className,
                result: "신청이 겹침",
                expected: "",
                symbol,
                application_type: types,
                approved: apps.every((item) => item.approved),
                can_register: false,
            });
            continue;
        }

        const app = apps[0];
        const className = app.class_name || entry.class_name;

        if (app.application_type === "지각·조퇴") {
            rows.push({
                date,
                student: entry.student,
                class_name: className,
                result: isEmpty ? "출결부에 없음" : "모르는 기호",
                expected: "",
                symbol,
                application_type: app.application_type,
                approved: app.approved,
                can_register: false,
            });
            continue;
        }

        const expected = expectedKindForApplication(app.application_type, app.kind);

        if (!isEmpty && symbolKind === null) {
            rows.push({
                date,
                student: entry.student,
                class_name: className,
                result: "모르는 기호",
                expected,
                symbol,
                application_type: app.application_type,
                approved: app.approved,
                can_register: false,
            });
            continue;
        }

        if (!expected) {
            rows.push({
                date,
                student: entry.student,
                class_name: className,
                result: "종류를 모름",
                expected: "",
                symbol,
                application_type: app.application_type,
                approved: app.approved,
                can_register: false,
            });
            continue;
        }

        if (isEmpty) {
            rows.push({
                date,
                student: entry.student,
                class_name: className,
                result: "출결부에 없음",
                expected,
                symbol: "",
                application_type: app.application_type,
                approved: app.approved,
                can_register: REGISTERABLE_TYPES.has(app.application_type) && app.approved && !isClosed,
            });
            continue;
        }

        if (symbolKind === expected) {
            matched += 1;
            continue;
        }

        rows.push({
            date,
            student: entry.student,
            class_name: className,
            result: "종류가 다름",
            expected,
            symbol,
            application_type: app.application_type,
            approved: app.approved,
            can_register: false,
        });
    }

    for (const entry of ledgerEntries) {
        if (!entry.student) continue;
        for (const [rawDate, rawSymbol] of Object.entries(entry.days)) {
            const parsed = parseIsoDateUtc(rawDate);
            if (!parsed) continue;
            if (parsed.utcMs < range.startMs || parsed.utcMs > range.endMs) continue;
            if (isWeekendUtc(parsed.utcMs) || holidaySet.has(parsed.text)) continue;

            const symbol = trimText(rawSymbol);
            if (!symbol) continue;
            if (handledLedgerDays.has(`${entry.index}|${parsed.text}`)) continue;

            const symbolKind = ATTENDANCE_SYMBOLS[symbol] || null;
            rows.push({
                date: parsed.text,
                student: entry.student,
                class_name: entry.class_name,
                result: symbolKind ? "신청서 없음" : "모르는 기호",
                expected: "",
                symbol,
                application_type: "",
                approved: false,
                can_register: false,
            });
        }
    }

    rows.sort((a, b) =>
        a.date.localeCompare(b.date)
        || a.student.localeCompare(b.student, "ko")
        || a.class_name.localeCompare(b.class_name, "ko")
        || a.result.localeCompare(b.result, "ko"),
    );

    return { matched, rows, closed: isClosed };
}

if (typeof module !== "undefined" && module.exports) {
    module.exports = { compareAttendance };
}
