const dateInput = document.querySelector("#selectedDate");
const lessonSummary = document.querySelector("#lessonSummary");
const lessonGroups = document.querySelector("#lessonGroups");
const weekView = document.querySelector("#weekView");
const calendarView = document.querySelector("#calendarView");
const studentView = document.querySelector("#studentView");
const emptyState = document.querySelector("#emptyState");
const viewButtons = [...document.querySelectorAll(".view-button")];
const calendarControls = document.querySelector("#calendarControls");
const weekendInput = document.querySelector("#weekendInput");
const cellHeightInput = document.querySelector("#cellHeightInput");
const cellHeightOutput = document.querySelector("#cellHeightOutput");
const STORAGE_KEY = "teacherlessonNeisCache";
const STUDENT_STATUS_KEY = "teacherlessonNeisStudentStatus";
const USE_EXTENSION_STORAGE = typeof chrome !== "undefined" && Boolean(chrome.storage?.local);
let activeView = "day";
let loadSequence = 0;
let visibleRecords = [];
let showWeekends = true;
let cellHeight = 160;
let studentStatus = null;
const expandedDates = new Set();

try {
    showWeekends = localStorage.getItem("teacherlessonShowWeekends") !== "false";
    const savedHeight = Number(localStorage.getItem("teacherlessonCalendarCellHeight"));
    if (Number.isFinite(savedHeight) && savedHeight >= 120 && savedHeight <= 360) cellHeight = savedHeight;
} catch (_) { }
weekendInput.checked = showWeekends;
cellHeightInput.value = String(cellHeight);
cellHeightOutput.value = `${cellHeight}px`;

const SUBJECT_COLORS = {
    국어: "#f59e0b", 수학: "#10b981", 사회: "#3b82f6", 과학: "#14b8a6", 도덕: "#84cc16",
    영어: "#818cf8", 음악: "#f97316", 미술: "#ec4899", 체육: "#f43f5e", 창체: "#eab308",
};
const FALLBACK_COLORS = ["#0ea5e9", "#8b5cf6", "#64748b", "#06b6d4", "#a855f7"];

function localIsoDate(date = new Date()) {
    const year = date.getFullYear();
    const month = String(date.getMonth() + 1).padStart(2, "0");
    const day = String(date.getDate()).padStart(2, "0");
    return `${year}-${month}-${day}`;
}

function parseIsoDate(value) {
    const [year, month, day] = String(value).split("-").map(Number);
    return new Date(year, month - 1, day, 12);
}

function weekDays(value) {
    const monday = parseIsoDate(value);
    monday.setDate(monday.getDate() - ((monday.getDay() + 6) % 7));
    return Array.from({ length: 5 }, (_, index) => {
        const date = new Date(monday);
        date.setDate(monday.getDate() + index);
        return date;
    });
}

function weekBounds(value) {
    const days = weekDays(value);
    return [localIsoDate(days[0]), localIsoDate(days[4])];
}

function monthBounds(value) {
    const [year, month] = value.split("-").map(Number);
    return [localIsoDate(new Date(year, month - 1, 1, 12)), localIsoDate(new Date(year, month, 0, 12))];
}

function monthCells(value) {
    const selected = parseIsoDate(value);
    const first = new Date(selected.getFullYear(), selected.getMonth(), 1, 12);
    const last = new Date(selected.getFullYear(), selected.getMonth() + 1, 0, 12);
    const offset = (first.getDay() + 6) % 7;
    const cellCount = Math.ceil((offset + last.getDate()) / 7) * 7;
    const start = new Date(first);
    start.setDate(first.getDate() - offset);
    return Array.from({ length: cellCount }, (_, index) => {
        const date = new Date(start);
        date.setDate(start.getDate() + index);
        return { date, iso: localIsoDate(date), inMonth: date.getMonth() === selected.getMonth() };
    });
}

function dateLabel(value, options = { month: "long", day: "numeric", weekday: "short" }) {
    return new Intl.DateTimeFormat("ko-KR", options).format(parseIsoDate(value));
}

function shortRange(start, end) {
    const options = { month: "numeric", day: "numeric", weekday: "short" };
    return `${dateLabel(start, options)} ~ ${dateLabel(end, options)}`;
}

function setView(view) {
    activeView = view;
    viewButtons.forEach((button) => {
        const active = button.dataset.view === view;
        button.classList.toggle("is-active", active);
        button.setAttribute("aria-pressed", String(active));
    });
    updatePeriodControls();
    loadLessons();
}

function updatePeriodControls() {
    const unit = activeView === "month" ? "달" : activeView === "week" ? "주" : "날";
    document.querySelector("#prevPeriod").setAttribute("aria-label", `이전 ${unit}`);
    document.querySelector("#prevPeriod").title = `이전 ${unit}`;
    document.querySelector("#nextPeriod").setAttribute("aria-label", `다음 ${unit}`);
    document.querySelector("#nextPeriod").title = `다음 ${unit}`;
}

function shiftPeriod(direction) {
    const date = parseIsoDate(dateInput.value || localIsoDate());
    if (activeView === "month") {
        const originalDay = date.getDate();
        date.setDate(1);
        date.setMonth(date.getMonth() + direction);
        const lastDay = new Date(date.getFullYear(), date.getMonth() + 1, 0).getDate();
        date.setDate(Math.min(originalDay, lastDay));
    } else {
        date.setDate(date.getDate() + direction * (activeView === "week" ? 7 : 1));
    }
    dateInput.value = localIsoDate(date);
    loadLessons();
}

function makeText(tag, className, value) {
    const element = document.createElement(tag);
    if (className) element.className = className;
    element.textContent = value || "";
    return element;
}

function colorForSubject(subject) {
    if (SUBJECT_COLORS[subject]) return SUBJECT_COLORS[subject];
    let hash = 0;
    for (const char of String(subject || "")) hash = (hash * 31 + char.charCodeAt(0)) | 0;
    return FALLBACK_COLORS[Math.abs(hash) % FALLBACK_COLORS.length];
}

function lessonCard(record, compact = false) {
    const card = document.createElement("article");
    card.className = `lesson-card${compact ? " is-compact" : ""}`;
    card.style.setProperty("--subject-color", colorForSubject(record.subject));

    card.append(makeText("div", "period-badge", `${record.period}교시`));
    const body = document.createElement("div");
    body.className = "lesson-body";
    const top = document.createElement("div");
    top.className = "lesson-topline";
    top.append(makeText("span", "subject-name", record.subject || "과목 미정"));

    const lessonNo = record.lesson_number
        ? `${record.lesson_number}${record.total_lessons ? `/${record.total_lessons}차시` : "차시"}`
        : "";
    if (lessonNo && !compact) top.append(makeText("span", "lesson-number", lessonNo));
    body.append(top);

    if (!compact && record.unit) body.append(makeText("div", "unit-name", record.unit));
    if (record.content) body.append(makeText("p", "lesson-content", record.content));
    if (!compact) {
        const pages = [record.textbook_page, record.additional_page].filter(Boolean);
        if (pages.length) body.append(makeText("div", "page-note", `교과서 ${pages.join(" · ")}쪽`));
    }
    card.append(body);
    return card;
}

function groupedByDate(records) {
    const groups = new Map();
    for (const record of records) {
        if (!groups.has(record.date)) groups.set(record.date, []);
        groups.get(record.date).push(record);
    }
    return groups;
}

function renderDay(records, selected) {
    lessonGroups.replaceChildren();
    emptyState.hidden = Boolean(records.length);
    if (!records.length) {
        emptyState.querySelector("h3").textContent = "이 날짜에는 수업 자료가 없습니다";
        emptyState.querySelector("p").textContent = "다른 날짜를 선택하거나 NEIS 주간학습 자료가 동기화됐는지 확인해 주세요.";
        return;
    }
    for (const record of records) lessonGroups.append(lessonCard(record));
}

function renderWeek(records, selected) {
    weekView.replaceChildren();
    emptyState.hidden = true;
    const groups = groupedByDate(records);
    const today = localIsoDate();

    for (const date of weekDays(selected)) {
        const iso = localIsoDate(date);
        const lessons = groups.get(iso) || [];
        const column = document.createElement("section");
        column.className = `week-day${iso === today ? " is-today" : ""}${iso === selected ? " is-selected" : ""}`;

        const heading = document.createElement("header");
        heading.className = "week-day-heading";
        const dayCopy = document.createElement("div");
        dayCopy.append(
            makeText("div", "weekday-name", dateLabel(iso, { weekday: "long" })),
            makeText("h3", "weekday-date", dateLabel(iso, { month: "long", day: "numeric" })),
        );
        if (iso === today) dayCopy.append(makeText("span", "today-marker", "오늘"));
        heading.append(dayCopy, makeText("span", "lesson-count", `${lessons.length}교시`));
        column.append(heading);

        const list = document.createElement("div");
        list.className = "week-lesson-list";
        if (lessons.length) lessons.forEach((lesson) => list.append(lessonCard(lesson)));
        else list.append(makeText("div", "week-empty", "수업 없음"));
        column.append(list);
        weekView.append(column);
    }
    weekView.append(makeText("div", "view-caption", "월요일부터 금요일까지 · 수업 자료가 없는 날도 함께 표시합니다."));
}

function renderMonth(records, selected) {
    calendarView.replaceChildren();
    emptyState.hidden = true;
    const groups = groupedByDate(records);
    const today = localIsoDate();
    const columns = showWeekends ? 7 : 5;
    const headings = document.createElement("div");
    headings.className = "calendar-weekdays";
    headings.style.setProperty("--calendar-columns", String(columns));
    const weekdayNames = showWeekends ? ["월", "화", "수", "목", "금", "토", "일"] : ["월", "화", "수", "목", "금"];
    weekdayNames.forEach((name, index) => {
        const label = makeText("div", `calendar-weekday${index > 4 ? " is-weekend" : ""}`, name);
        headings.append(label);
    });
    calendarView.append(headings);

    const grid = document.createElement("div");
    grid.className = "calendar-grid";
    grid.style.setProperty("--calendar-columns", String(columns));
    grid.style.setProperty("--calendar-cell-height", `${cellHeight}px`);
    const visibleLessonLimit = Math.max(3, Math.floor((cellHeight - 52) / 36));
    const cells = monthCells(selected).filter((cell) => showWeekends || (cell.date.getDay() !== 0 && cell.date.getDay() !== 6));
    for (const cell of cells) {
        const lessons = groups.get(cell.iso) || [];
        const day = document.createElement("article");
        day.className = `calendar-day${cell.inMonth ? "" : " is-outside"}${cell.iso === today ? " is-today" : ""}${cell.iso === selected ? " is-selected" : ""}`;
        day.dataset.date = cell.iso;
        if (cell.inMonth) {
            day.setAttribute("aria-label", `${dateLabel(cell.iso, { year: "numeric", month: "long", day: "numeric" })}, 수업 ${lessons.length}개`);
        }

        const top = document.createElement("div");
        top.className = "calendar-day-top";
        if (cell.inMonth) {
            const dateButton = makeText("button", "calendar-date-button", String(cell.date.getDate()));
            dateButton.type = "button";
            dateButton.title = "눌러서 하루 수업 보기";
            dateButton.addEventListener("click", () => {
                dateInput.value = cell.iso;
                setView("day");
            });
            top.append(dateButton);
        } else {
            top.append(makeText("span", "calendar-date", String(cell.date.getDate())));
        }
        if (lessons.length) top.append(makeText("span", "calendar-count", `${lessons.length}교시`));
        else if (cell.iso === today) top.append(makeText("span", "today-marker", "오늘"));
        day.append(top);

        const previews = document.createElement("div");
        previews.className = "month-lesson-list";
        const expanded = expandedDates.has(cell.iso);
        const visibleLessons = expanded ? lessons : lessons.slice(0, visibleLessonLimit);
        for (const lesson of visibleLessons) {
            const preview = document.createElement("div");
            preview.className = "month-lesson";
            preview.style.setProperty("--subject-color", colorForSubject(lesson.subject));
            preview.append(
                makeText("span", "month-period", `${lesson.period}교시`),
                makeText("span", "month-subject", lesson.subject || "과목 미정"),
            );
            const summary = lesson.content || lesson.unit;
            if (summary) preview.append(makeText("span", "month-content", summary));
            previews.append(preview);
        }
        if (lessons.length > visibleLessonLimit) {
            const moreButton = makeText("button", "month-more", expanded ? "접기" : `+ ${lessons.length - visibleLessonLimit}개 수업`);
            moreButton.type = "button";
            moreButton.dataset.expandDate = cell.iso;
            moreButton.setAttribute("aria-expanded", String(expanded));
            moreButton.addEventListener("click", () => {
                if (expandedDates.has(cell.iso)) expandedDates.delete(cell.iso);
                else expandedDates.add(cell.iso);
                renderMonth(records, selected);
                requestAnimationFrame(() => calendarView.querySelector(`[data-expand-date="${cell.iso}"]`)?.focus());
            });
            previews.append(moreButton);
        }
        day.append(previews);
        grid.append(day);
    }
    calendarView.append(grid);
    if (!records.length) {
        calendarView.append(makeText("div", "calendar-note", "이 달에 저장된 수업 자료가 없습니다."));
    }
}

function renderStudentView(status, selected) {
    studentView.replaceChildren();
    const dateTitle = dateLabel(selected, { year: "numeric", month: "long", day: "numeric", weekday: "long" });
    const intro = makeText("div", "student-view-intro", "출결은 선택한 날짜 기준입니다. 신청서는 마지막 조회에서 가져온 결과 전체를 보여줍니다. 사유·보호자 연락처·상세 내용은 저장하지 않습니다.");
    studentView.append(intro);
    if (!status) {
        const empty = makeText("div", "student-empty", "학생 현황 자료가 없습니다. NEIS에서 확장 프로그램을 열고 ‘오늘 학생 현황 조회’를 눌러 주세요.");
        studentView.append(empty);
        return;
    }

    const updated = status.updatedAt
        ? new Intl.DateTimeFormat("ko-KR", { month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit" }).format(new Date(status.updatedAt))
        : "시간 미상";
    studentView.append(makeText("div", "student-view-meta", `${dateTitle} · NEIS 조회 ${updated}`));
    if (status.errors?.length) {
        studentView.append(makeText("div", "student-view-warning", `일부 조회에 실패했습니다. 성공한 화면은 저장했고 실패한 구역은 이전 자료를 유지했습니다. ${status.errors.join(" · ")}`));
    }

    const attendance = (status.attendance || []).filter((row) => row.date === selected);
    const absenceApplications = status.absenceApplications || [];
    const experientialApplications = status.experientialApplications || [];
    const applicationsForDate = [
        ...absenceApplications.filter((row) => row.date <= selected && selected <= row.end_date)
            .map((row) => ({ ...row, application_type: "결석 신고" })),
        ...experientialApplications.filter((row) => row.date <= selected && selected <= row.end_date)
            .map((row) => ({ ...row, application_type: "체험학습" })),
        ...(status.lateEarlyApplications || []).filter((row) => row.date === selected)
            .map((row) => ({ ...row, application_type: "지각·조퇴" })),
    ];

    const failed = new Set(status.failedSections || []);
    function addGroup(title, records, type, key) {
        const sectionFailed = failed.has(key)
            || (key === "today_applications" && ["absence_applications", "experiential_applications", "late_early_applications"].some((source) => failed.has(source)));
        const section = document.createElement("section");
        section.className = `student-group student-group-${type}`;
        const heading = document.createElement("header");
        heading.className = "student-group-heading";
        heading.append(makeText("h3", "", title), makeText("span", "student-group-count", `${records.length}건${sectionFailed ? " · 일부 갱신 실패" : ""}`));
        section.append(heading);
        if (sectionFailed) {
            section.append(makeText("div", "student-section-warning", records.length ? "이번 조회 실패 · 아래는 이전 저장 자료입니다." : "조회 실패 · 이전 저장 자료가 없습니다."));
        }
        if (!records.length) {
            const emptyMessage = sectionFailed
                ? "표시할 저장 자료 없음"
                : type === "attendance"
                    ? "NEIS 출결부에 기록된 특이사항이 없습니다. 출결부는 신청 내용을 확인한 뒤 나중에 기록할 수 있습니다."
                    : type === "today-applications"
                        ? "선택한 날짜와 겹치는 결석·지각·조퇴·체험학습 신청이 없습니다."
                        : "해당 조회기간 자료 없음";
            section.append(makeText("p", "student-group-empty", emptyMessage));
        } else {
            const list = document.createElement("div");
            list.className = "student-event-list";
            for (const record of records) {
                const article = document.createElement("article");
                article.className = `student-event-card student-event-${type}`;
                const main = document.createElement("div");
                main.className = "student-event-main";
                main.append(makeText("strong", "student-event-name", record.student));
                if (record.class_name) main.append(makeText("span", "student-event-class", record.class_name));
                const tag = makeText("span", "student-event-tag", record.application_type || record.kind);
                const meta = document.createElement("div");
                meta.className = "student-event-meta";
                if (type === "attendance") {
                    const count = Number(record.count);
                    meta.textContent = `${Number.isFinite(count) ? count : 1}일`;
                } else if (type === "today-applications") {
                    const range = record.date === record.end_date
                        ? dateLabel(record.date)
                        : `${dateLabel(record.date)} ~ ${dateLabel(record.end_date)}`;
                    meta.textContent = [range, record.status, record.approval_status].filter(Boolean).join(" · ");
                } else {
                    const range = record.date === record.end_date
                        ? dateLabel(record.date)
                        : `${dateLabel(record.date)} ~ ${dateLabel(record.end_date)}`;
                    const statuses = [record.status, record.approval_status].filter(Boolean).join(" · ");
                    meta.textContent = [range, statuses].filter(Boolean).join(" · ");
                }
                article.append(main, tag, meta);
                list.append(article);
            }
            section.append(list);
        }
        studentView.append(section);
    }

    function addAttendanceCompareGroup(ledger) {
        const allApplications = [
            ...absenceApplications.map((row) => ({ ...row, application_type: "결석 신고" })),
            ...experientialApplications.map((row) => ({ ...row, application_type: "체험학습" })),
            ...(status.lateEarlyApplications || []).map((row) => ({ ...row, application_type: "지각·조퇴" })),
        ];
        const comparison = compareAttendance({
            month: ledger.month,
            applications: allApplications,
            ledger: ledger.students,
            holidays: ledger.holidays,
            closed: ledger.closed,
        });
        const section = document.createElement("section");
        section.className = "student-group student-group-compare";
        const heading = document.createElement("header");
        heading.className = "student-group-heading";
        const countLabel = `어긋남 ${comparison.rows.length}건 · 맞음 ${comparison.matched}건${comparison.closed ? " · 마감됨" : ""}`;
        heading.append(makeText("h3", "", "출결부와 맞춰 보기"), makeText("span", "student-group-count", countLabel));
        section.append(heading);
        if (comparison.closed) {
            section.append(makeText("div", "student-section-warning", "마감된 달입니다. 등록할 수 없습니다."));
        }
        // 신청서를 못 읽었으면 '신청서 없음'·'모두 맞습니다'가 틀릴 수 있다.
        const applicationsFailed = ["absence_applications", "experiential_applications", "late_early_applications"].some((key) => failed.has(key));
        if (applicationsFailed) {
            section.append(makeText("div", "student-section-warning", "신청서 일부를 이번에 못 읽었습니다. 아래 결과는 정확하지 않을 수 있습니다."));
        }
        if (!comparison.rows.length) {
            const allMatched = comparison.matched > 0 && !applicationsFailed;
            section.append(makeText("p", `student-group-empty${allMatched ? " student-compare-ok" : ""}`,
                allMatched ? "모두 맞습니다" : "어긋난 것을 찾지 못했습니다"));
        } else {
            const list = document.createElement("div");
            list.className = "student-event-list";
            for (const row of comparison.rows) {
                const article = document.createElement("article");
                article.className = "student-event-card student-event-compare";
                const main = document.createElement("div");
                main.className = "student-event-main";
                main.append(makeText("strong", "student-event-name", row.student));
                if (row.class_name) main.append(makeText("span", "student-event-class", row.class_name));
                const tag = makeText("span", "student-event-tag", row.result);
                const metaParts = [
                    dateLabel(row.date),
                    row.application_type,
                    row.expected ? `신청 ${row.expected}` : "",
                    row.symbol ? `출결부 ${row.symbol}` : "",
                    row.application_type ? (row.approved ? "결재완료" : "결재 미확인") : "",
                    row.can_register ? "등록 가능" : "",
                ].filter(Boolean);
                article.append(main, tag, makeText("div", "student-event-meta", metaParts.join(" · ")));
                list.append(article);
            }
            section.append(list);
        }
        studentView.append(section);
    }

    addGroup("선택 날짜 출결 현황 · 신청서 기준", applicationsForDate, "today-applications", "today_applications");
    const ledger = status.attendanceLedger;
    const selectedMonth = String(selected || "").slice(0, 7);
    if (ledger && ledger.month && ledger.month === selectedMonth && Array.isArray(ledger.students) && typeof compareAttendance === "function") {
        addAttendanceCompareGroup(ledger);
    }
    addGroup("출결부 기록 · 나중에 입력한 특이사항", attendance, "attendance", "attendance");
    addGroup("결석 신고서 · 조회 기간 전체", absenceApplications, "absence", "absence_applications");
    addGroup("체험학습 신청서 · 조회 결과 전체", experientialApplications, "fieldtrip", "experiential_applications");
}

function setEmptyError(message) {
    emptyState.hidden = false;
    emptyState.querySelector("h3").textContent = "수업 자료를 불러오지 못했습니다";
    emptyState.querySelector("p").textContent = message;
}

async function loadLessons() {
    const sequence = ++loadSequence;
    const selected = dateInput.value || localIsoDate();
    let [start, end] = [selected, selected];
    let title = `${dateLabel(selected)} 수업`;
    if (activeView === "week") {
        [start, end] = weekBounds(selected);
        title = "주간 수업 보드";
    } else if (activeView === "month") {
        [start, end] = monthBounds(selected);
        title = `${dateLabel(selected, { year: "numeric", month: "long" })} 수업 달력`;
    }

    document.querySelector("#listTitle").textContent = title;
    document.querySelector("#rangeLabel").textContent = start === end ? dateLabel(start) : shortRange(start, end);
    document.querySelector("#summaryRange").textContent = activeView === "day"
        ? dateLabel(start)
        : activeView === "week"
            ? shortRange(start, end)
            : activeView === "month"
                ? dateLabel(selected, { year: "numeric", month: "long" })
                : dateLabel(selected);
    lessonSummary.hidden = activeView === "students";
    lessonGroups.hidden = activeView !== "day";
    weekView.hidden = activeView !== "week";
    calendarView.hidden = activeView !== "month";
    studentView.hidden = activeView !== "students";
    calendarControls.hidden = activeView !== "month";
    emptyState.hidden = true;

    try {
        let payload;
        if (USE_EXTENSION_STORAGE) {
            const stored = await chrome.storage.local.get(STORAGE_KEY);
            payload = {
                records: (stored[STORAGE_KEY]?.records || []).filter((record) => start <= record.date && record.date <= end),
            };
        } else {
            const params = new URLSearchParams({ start_date: start, end_date: end });
            const response = await fetch(`/api/lessons?${params}`);
            payload = await response.json();
            if (!response.ok) throw new Error(payload.error || "수업 자료를 불러오지 못했습니다.");
        }
        if (sequence !== loadSequence) return;

        const records = (payload.records || []).sort((a, b) =>
            a.date.localeCompare(b.date) || Number(a.period) - Number(b.period) || a.subject.localeCompare(b.subject),
        );
        visibleRecords = records;
        document.querySelector("#lessonCount").textContent = String(records.length);
        if (activeView === "week") renderWeek(records, selected);
        else if (activeView === "month") renderMonth(records, selected);
        else if (activeView === "students") renderStudentView(studentStatus, selected);
        else renderDay(records, selected);
    } catch (error) {
        if (sequence === loadSequence) setEmptyError(error.message);
    }
}

async function loadStatus() {
    try {
        let status;
        if (USE_EXTENSION_STORAGE) {
            const stored = await chrome.storage.local.get(STORAGE_KEY);
            const cache = stored[STORAGE_KEY] || {};
            status = {
                count: cache.records?.length || 0,
                last_imported_at: cache.updatedAt || null,
                range_start: cache.rangeStart || null,
                range_end: cache.rangeEnd || null,
            };
        } else {
            const response = await fetch("/api/status");
            if (!response.ok) throw new Error("상태를 불러오지 못했습니다.");
            status = await response.json();
        }
        document.querySelector("#lastImported").textContent = status.last_imported_at
            ? new Intl.DateTimeFormat("ko-KR", { month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit" }).format(new Date(status.last_imported_at))
            : "-";
        document.querySelector("#syncStatus").textContent = status.count
            ? `${status.count}개 저장 · 최근 가져온 ${status.range_start} ~ ${status.range_end}`
            : "NEIS 자료를 아직 가져오지 않았습니다.";
    } catch {
        document.querySelector("#syncStatus").textContent = USE_EXTENSION_STORAGE
            ? "Chrome 로컬 저장자료를 읽을 수 없습니다."
            : "뷰어 서버에 연결할 수 없습니다.";
    }
}

async function loadStudentStatus() {
    if (!USE_EXTENSION_STORAGE) return;
    try {
        const stored = await chrome.storage.local.get(STUDENT_STATUS_KEY);
        studentStatus = stored[STUDENT_STATUS_KEY] || null;
        if (activeView === "students") renderStudentView(studentStatus, dateInput.value || localIsoDate());
    } catch {
        studentStatus = null;
    }
}

dateInput.value = localIsoDate();
dateInput.addEventListener("change", loadLessons);
document.querySelector("#todayButton").addEventListener("click", () => {
    dateInput.value = localIsoDate();
    loadLessons();
});
document.querySelector("#prevPeriod").addEventListener("click", () => shiftPeriod(-1));
document.querySelector("#nextPeriod").addEventListener("click", () => shiftPeriod(1));
document.querySelector("#refreshButton").addEventListener("click", () => {
    loadStatus();
    loadLessons();
});
viewButtons.forEach((button) => button.addEventListener("click", () => setView(button.dataset.view)));
weekendInput.addEventListener("change", () => {
    showWeekends = weekendInput.checked;
    try { localStorage.setItem("teacherlessonShowWeekends", String(showWeekends)); } catch (_) { }
    if (activeView === "month") renderMonth(visibleRecords, dateInput.value || localIsoDate());
});
cellHeightInput.addEventListener("input", () => {
    cellHeight = Number(cellHeightInput.value);
    cellHeightOutput.value = `${cellHeight}px`;
    if (activeView === "month") renderMonth(visibleRecords, dateInput.value || localIsoDate());
});
cellHeightInput.addEventListener("change", () => {
    try { localStorage.setItem("teacherlessonCalendarCellHeight", String(cellHeight)); } catch (_) { }
});
updatePeriodControls();
loadStatus();
loadLessons();
loadStudentStatus();
if (USE_EXTENSION_STORAGE) {
    chrome.storage.onChanged.addListener((changes, area) => {
        if (area === "local" && changes[STORAGE_KEY]) {
            loadStatus();
            loadLessons();
        }
        if (area === "local" && changes[STUDENT_STATUS_KEY]) {
            studentStatus = changes[STUDENT_STATUS_KEY].newValue || null;
            if (activeView === "students") renderStudentView(studentStatus, dateInput.value || localIsoDate());
        }
    });
} else {
    window.setInterval(() => {
        loadStatus();
        loadLessons();
    }, 12000);
}
