// 상신 전 서류점검: 신청 한 건을 받아 고칠 것(fix)·확인할 것(look)을 돌려주는 순수 함수.
// 화면(DOM)·chrome API·저장소를 쓰지 않는다. 팝업(브라우저)과 Node 시험 둘 다에서 불러온다.
// popup.js 와 이름이 겹치지 않게 감싸고 checkBeforeSubmit·buildParentMessage 만 내놓는다.
//
// item: { kind, reason, teacher_reason, selected_teacher_reason, absence_category,
//         absence_category_code, selected_absence_category_code, content }
//   content 는 체험학습 목록의 experLrnCn(신청·보고 내용). 칸이 없으면 빈 것으로 본다.
(function (root) {
    "use strict";

    const EXPERIENCE_KINDS = new Set(["체험학습신청서", "체험학습보고서"]);
    const ABSENCE_KIND = "결석신고";
    const MIN_CONTENT_LENGTH = 50;
    const RECOGNIZED_ABSENCE_CODE = "02"; // 인정결석
    const PARENT_NAME_PLACEHOLDER = "{학생}";

    const VISIT_PATTERN = /병원|검진|진료|다녀/;
    const INFECTIOUS_PATTERN = /독감|인플루엔자|코로나|수두|볼거리|유행성|수족구|홍역|백일해|성홍열|노로|로타|마이코플라[스즈]마|전염|감염병/;

    // '병원에 간다'는 말을 이루는 낱말. 사유가 이 낱말들만으로 다 이루어지면 증상·병명·진료과가 없는 것이다.
    // 일부를 지우고 남은 것을 보지 않고 전체가 맞는지만 보므로 병명(간염·감기 등)이 깎이지 않는다.
    // 목록에 없는 말이 하나라도 있으면 경고하지 않는다(모르는 병명을 잘못 걸지 않게).
    const VISIT_WORDS = [
        "병원", "대학", "종합", "검진", "정기", "건강", "진료", "진찰", "치료", "검사", "통원", "외래", "내원", "방문", "예약", "상담",
        "다녀", "다녀옴", "다녀옵니다", "다녀올", "다녀오겠습니다", "다녀왔습니다", "다녀와야", "다녀오기", "다녀오려고", "다녀오느라",
        "옵니다", "왔습니다", "오겠습니다", "올게요", "간다", "갑니다", "갔다", "갔습니다", "가야", "가서", "가기", "가느라", "가게",
        "감", "갈", "옴", "함", "됨", "해서", "하여", "합니다", "했습니다", "하기", "하느라", "하고", "예정", "예정입니다", "예정임",
        "받고", "받음", "받으러", "받기", "받습니다", "받아야", "다녀와서",
        "결석", "결석합니다", "출석", "등교", "못", "못함", "어려움",
        "인해", "인한", "으로", "로", "에", "을", "를", "은", "는", "도", "의", "이", "가", "및", "후", "차", "등",
        "때문", "때문에", "위해", "위하여", "위한", "관계", "사유", "개인", "사정", "일",
        "몸", "몸이", "안", "좋아", "좋아서", "아파", "아파서", "아픔",
        "오늘", "내일", "어제", "오전", "오후", "월", "시", "하루", "종일",
        "아이", "학생", "자녀", "가족", "부모님", "엄마", "아빠", "함께", "같이",
        "입니다", "요", "니다", "습니다",
    ];
    // '과·와'는 홀로 낱말로 두지 않고 방문 낱말 뒤에 붙은 꼴만 인정한다. 홀로 두면 '안과'가 '안'+'과'로 읽힌다.
    const JOINED_WORDS = ["병원", "검진", "진료", "진찰", "치료", "검사", "상담", "방문"]
        .flatMap((word) => [`${word}과`, `${word}와`]);
    const VISIT_WORD_SET = new Set([...VISIT_WORDS, ...JOINED_WORDS]);
    const LONGEST_VISIT_WORD = Math.max(...[...VISIT_WORD_SET].map((word) => word.length));

    function clean(value) {
        return String(value ?? "").replace(/\s+/g, " ").trim();
    }

    function onlyVisitWords(reason) {
        const letters = reason.replace(/[^\p{L}]/gu, "");
        const reachable = [true];
        for (let end = 1; end <= letters.length; end += 1) {
            for (let size = 1; size <= Math.min(end, LONGEST_VISIT_WORD); size += 1) {
                if (reachable[end - size] && VISIT_WORD_SET.has(letters.slice(end - size, end))) {
                    reachable[end] = true;
                    break;
                }
            }
        }
        return Boolean(reachable[letters.length]);
    }

    function isRecognizedAbsence(item) {
        // 팝업에서 결석 구분을 바꿨으면 바꾼 값을 따른다.
        const code = clean(item.selected_absence_category_code || item.absence_category_code);
        if (code) return code === RECOGNIZED_ABSENCE_CODE;
        const name = clean(item.absence_category);
        return name.includes("인정") && !name.includes("미인정");
    }

    function issue(level, code, message, action) {
        return { level, code, message, action };
    }

    function checkExperience(item) {
        const length = Array.from(clean(item.content)).length;
        if (!length) {
            return [issue("fix", "experience_content_empty",
                "체험학습 내용 칸이 비어 있어요.",
                "학교 서식을 붙였으면 괜찮아요. 나이스에서 붙임을 열어 보세요.")];
        }
        if (length < MIN_CONTENT_LENGTH) {
            const last = item.kind === "체험학습보고서" ? "학습결과" : "학습계획";
            return [issue("look", "experience_content_short",
                "체험학습 내용이 짧아요.",
                `목적·내용·${last}이 다 있는지 보세요.`)];
        }
        return [];
    }

    function checkAbsence(item) {
        const issues = [];
        const reason = clean(item.reason);
        const opinion = clean(item.selected_teacher_reason ?? item.teacher_reason);
        // 담임의견도 '병원 진료'처럼 간다는 말뿐이면 증상·병명을 적은 것이 아니다.
        const opinionSaysNothing = !opinion || onlyVisitWords(opinion);
        const hospitalOnly = opinionSaysNothing && VISIT_PATTERN.test(reason) && onlyVisitWords(reason);

        if (hospitalOnly) {
            issues.push(issue("fix", "absence_reason_visit_only",
                "결석 사유에 병원에 간다는 말만 있어요.",
                "담임의견에 증상이나 병명을 적어 주세요."));
        } else if (!opinion && !reason) {
            issues.push(issue("fix", "absence_reason_empty",
                "결석 사유와 담임의견이 모두 비어 있어요.",
                "담임의견에 결석 사유를 적어 주세요."));
        }
        if (hospitalOnly || isRecognizedAbsence(item) || INFECTIOUS_PATTERN.test(reason)) {
            issues.push(issue("look", "absence_evidence",
                "증빙서류가 필요한 건일 수 있어요.",
                "병명이 나온 증빙서류가 있는지 보세요."));
        }
        return issues;
    }

    function checkBeforeSubmit(item) {
        if (!item) return [];
        if (EXPERIENCE_KINDS.has(item.kind)) return checkExperience(item);
        if (item.kind === ABSENCE_KIND) return checkAbsence(item);
        return [];
    }

    // 학부모께 보낼 글. 이름 자리({학생})는 팝업이 화면에서 채운다. 보내지는 않는다.
    function buildParentMessage(item) {
        if (!item || !EXPERIENCE_KINDS.has(item.kind)) return "";
        const report = item.kind === "체험학습보고서";
        const document = report ? "교외체험학습 보고서" : "교외체험학습 신청서";
        const items = report ? "체험 목적, 체험 내용, 학습결과" : "체험 목적, 체험 내용, 학습계획";
        return [
            "안녕하세요, 담임입니다.",
            `보내 주신 ${PARENT_NAME_PLACEHOLDER} 학생의 ${document} 잘 받았습니다.`,
            `결재를 올리려면 ${items} 세 가지가 필요해서 번거로우시겠지만 보완을 부탁드립니다.`,
            "학교 서식에 적어 붙여 주셔도 됩니다.",
            "감사합니다.",
        ].join("\n");
    }

    const api = { checkBeforeSubmit, buildParentMessage, PARENT_NAME_PLACEHOLDER };
    if (typeof module !== "undefined" && module.exports) module.exports = api;
    else Object.assign(root, { checkBeforeSubmit, buildParentMessage });
})(typeof globalThis !== "undefined" ? globalThis : this);
