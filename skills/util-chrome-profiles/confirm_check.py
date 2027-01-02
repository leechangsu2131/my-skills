"""util-chrome-profiles 실제 확인을 기록(로그)으로 판정하는 읽기 전용 도구 (ISSUE-150).

읽는 파일 (모두 읽기만 함, 아무 파일도 고치지 않음):
  - <data_dir>/automation.log  (`[YYYY-MM-DD HH:MM:SS] 제목` + 이어지는 줄)
  - <data_dir>/error.log       (`[YYYY-MM-DD HH:MM:SS]` + 이어지는 줄)
  - <data_dir>/diagnostics/events.jsonl*

사용법:
    python confirm_check.py                  # 표 출력
    python confirm_check.py --md             # ISSUES.md 에 붙이기 좋은 마크다운 표
    python confirm_check.py --json           # JSON 출력
    python confirm_check.py --issue 125      # 한 이슈만 보기
    python confirm_check.py --data-dir PATH  # 다른 로그 폴더 지정
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

SKILL = "util-chrome-profiles"
HEADER_RE = re.compile(r"^\[(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})\]\s*(.*)$")
SAMPLE_LIMIT = 40

STATUS_OK = "확인됨"
STATUS_BAD = "오류"
STATUS_NONE = "신호 없음"
STATUS_UNDEF = "신호 미정"

# 순서표 17번(137~144·136·134·132·131·130·129·128·126·127·125·122·121·120·119·108·104·103·101·097·133) + 147·148.
# ok/bad 정규식은 실제 코드의 automation_log·record_event 문구에서만 가져온다(추측 금지).
# ok 가 비어 있으면 로그를 남기지 않는 기능 = '신호 미정'(총괄·선생님이 화면으로 확인).
SIGNALS: dict[int, dict[str, object]] = {
    280: {"what": "첫 매니저 점검이 끝까지 도는지", "ok": [r"첫 점검 마침"], "bad": [r"켤 때 첫 점검 오류 — 그대로 켬"], "since": "2026-12-28"},
    281: {"what": "읽기 권한 문구를 읽고 허용 단추를 누르는지", "ok": [r"읽기 권한 요청 읽고 허용"], "bad": [], "since": "2026-12-28"},
    282: {"what": "이어 보내기 성공·중복 재시도 방지", "ok": [r"창 뒤 이어 보내기 성공"], "bad": [], "since": "2026-12-28"},
    283: {"what": "이 PC 전용 명령 폴더 저장", "ok": [r"이 PC 폴더 따로 저장"], "bad": [], "since": "2026-12-28"},
    284: {"what": "세로줄 작업을 실제 대화와 분리", "ok": [r"다른 대화로 작업표시 분리"], "bad": [], "since": "2026-12-28"},
    285: {"what": "다른 창에서 끝난 일 이어서 방지", "ok": [r"다른 창이 합친 일 끝남 처리"], "bad": [], "since": "2026-12-28"},
    286: {"what": "총괄이 문서로 끝낸 일 이어서 방지", "ok": [r"총괄이 끝낸 일이라 이어서 뺌: .+"], "bad": [], "since": "2026-12-29"},
    74: {
        "what": "읽은 대화 글이 쌓이고, 본문에서 찾아지는지",
        "ok": [r"확인 신호 — 본문에서 찾음: \d+개 대화 · \d+ms \(ISSUE-74\)"],
        "bad": [r"대화 글 (?:모음|찾기) 실패 \(ISSUE-074\)"],
        "since": "2026-12-26",
    },
    145: {
        "what": "작업 줄을 눌러 그 일을 한 대화로 갔는지",
        "ok": [r"확인 신호 — 작업에서 대화로: \S+ → .+ \(ISSUE-145\)"],
        "bad": [],
        "since": "2026-12-26",
    },
    146: {
        "what": "대화 제목에 해당 그룹 작업표의 짧은 이름을 붙임",
        "ok": [r"대화 이름에 작업 이름 붙임: [A-Z]{1,2}\d+(?:-\d+)? .+"],
        "bad": [],
        "since": "2026-12-26",
    },
    256: {
        "what": "신고 입력 창 바로 앞으로 가져옴 · 명령 창 결과를 대화에 보내고 확인",
        "ok": [r"확인 신호 — 신고 창 바로 앞으로: \d+ ms \(ISSUE-256\)",
               r"확인 신호 — 명령 창 결과 보냄: .+ \(ISSUE-256\)"],
        "bad": [],
        "since": "2026-12-26",
    },
    301: {
        "what": "명령 결과를 기다렸다가 한 번 보내기 · 이미 보낸 결과 중복 방지",
        "ok": [r"확인 신호 — 기다렸다가 결과 보냄: .+ \(ISSUE-301\)",
               r"확인 신호 — 이미 보내셔서 결과 안 넣음: .+ \(ISSUE-301\)"],
        "bad": [],
        "since": "2027-01-02",
    },
    271: {
        "what": "안 쓰고 남은 프로그램 정리 또는 고른 프로그램 닫기",
        "ok": [r"확인 신호 — (?:남은 프로그램 닫음: \d+개|고르신 프로그램 닫음: \d+개) \(ISSUE-271\)"],
        "bad": [r"남은 프로그램 정리 못 함 \(ISSUE-271\)"],
        "since": "2026-12-27",
    },
    97: {
        "what": "화면 확인: 다시 연 창이 답을 쓰는 중이었을 때 끝난 뒤 '다음'을 안 보내는지",
        "ok": [r"확인 신호 — .*\(ISSUE-97\)"],
        "bad": [],
        "since": "2026-12-12",
    },
    101: {
        "what": "화면 확인: 켤 때 pc_limits.startup_open 개수만큼만 Claude 창이 열리는지",
        "ok": [r"확인 신호 — .*\(ISSUE-101\)"],
        "bad": [],
        "since": "2026-12-14",
    },
    103: {
        "what": "화면 확인: 창 수 제한에 걸려도 하나씩 직접 열기는 바로 뜨는지",
        "ok": [r"확인 신호 — .*\(ISSUE-103\)"],
        "bad": [],
        "since": "2026-12-14",
    },
    104: {
        "what": "긴 글 전송 뒤 confirm_sent 확인(현황판 답 보내기·맡기기 성공/실패)",
        "ok": [
            r"^현황판 답 보내기\n[\s\S]*?성공 ",
            r"^맡기기\n[\s\S]*?성공 ",
        ],
        "bad": [
            r"^현황판 답 보내기\n[\s\S]*?실패 ",
            r"^맡기기\n[\s\S]*?프로젝트 입력칸에 글을 못 넣음",
        ],
        "since": "2026-12-14",
    },
    108: {
        "what": "복원 작은 창 '복구' 클릭 후 탭 수 확인",
        "ok": [
            r"^페이지 복원 작은 창 → 복구",
        ],
        "bad": [],
        "since": "2026-12-15",
    },
    119: {
        "what": "화면 확인: 현황판 작업별 이력 표에 안 끝난 일·5일 안 끝난 일·지나온 작업자·선행이 보이는지",
        "ok": [r"확인 신호 — .*\(ISSUE-119\)"],
        "bad": [],
        "since": "2026-12-18",
    },
    120: {
        "what": "'하나씩 이어서' 시작·계정 끝·완료 기록",
        "ok": [
            r"^하나씩 이어서 시작\b",
            r"^하나씩 이어서 — 계정 끝\b",
            r"^하나씩 이어서 완료\b",
        ],
        "bad": [
            r"^하나씩 이어서 — 계정 끝\n[\s\S]*?(?:창이 안 뜸|30분 초과)",
        ],
        "since": "2026-12-18",
    },
    121: {
        "what": "단축키(Ctrl+Alt+R) 코드 블록 CLI 실행 결과",
        "ok": [
            r"^코드 블록 실행\n[\s\S]*?→ 종료 0\b",
        ],
        "bad": [
            r"^코드 블록 실행\n[\s\S]*?→ (?:시간 초과|종료 [1-9]\d*)",
        ],
        "since": "2026-12-18",
    },
    122: {
        "what": "화면 확인: Alt+Shift+1~8·0 으로 맨 앞 창이 모니터 칸·최대화 자리로 이동하는지",
        "ok": [r"확인 신호 — .*\(ISSUE-122\)"],
        "bad": [r"^단축키 등록 실패\n[\s\S]*?slot_"],
        "since": "2026-12-18",
    },
    125: {
        "what": "이어서 때 단추를 눌렀는지",
        "ok": [
            r"^② 계속 일괄 진행\n[\s\S]*?성공 [^\n]*누름",
            r"^소진으로 연 창 단추\n[\s\S]*?누름",
        ],
        "bad": [
            r"^② 계속 일괄 진행\n[\s\S]*?입력칸에 못 넣음",
        ],
        "since": "2026-12-18",
    },
    156: {
        "what": "소진 이어서가 단추를 누르거나 답 시작을 확인했는지",
        "ok": [
            r"성공 [^\n]*보냄 · 답 시작 확인 \(ISSUE-156\)",
            r"^② 계속 일괄 진행\n[\s\S]*?성공 [^\n]*누름",
        ],
        "bad": [r"답 시작이 안 보임", r"누를 단추 없음\(입력 안 함\)", r"입력칸에 못 넣음", r"이어서 못 함 \(ISSUE-156\)[\s\S]*?기한 지남", r"→ 기한 지남"],
        "since": "2026-12-20",
    },
    157: {
        "what": "권한 요청 자동 허용 신호 및 원인 진단",
        "ok": [r"^권한 요청 자동 허용\b"],
        "bad": [r"^권한 요청 — (?:단추 못 찾음|오류|문구 못 읽음) \(ISSUE-157\)"],
        "since": "2026-12-24 17:50",   # 그 앞은 설정 화면을 센 헛알림(202 에서 막음)과 새 문구 '저장소를 추가' 전
    },
    158: {
        "what": "claude.ai 에서 손으로 바꾼 대화 제목을 지킴(두 번 연달아 본 뒤)",
        "ok": [r"확인 신호 — 선생님 제목 변경 지킴 .*\(ISSUE-158\)", r"^자동 제목 — 선생님이 바꾼 이름 지킴 \(ISSUE-158\)"],
        "bad": [],
        "since": "2026-12-20",
    },
    167: {
        "what": "마지막 메시지 그룹의 이어서 단추 누름",
        "ok": [
            r"^소진으로 연 창 단추\n[^\n]*'(?:계속|다시 시도|Continue|Retry|재시도: [^']*)' 누름",
            r"^② 계속 일괄 진행\n[^\n]*성공 [^\n]*'(?:계속|다시 시도|Continue|Retry|재시도: [^']*)' 누름",
        ],
        "bad": [],
        "since": "2026-12-20",
    },
    179: {
        "what": "소진된 것 모두 이어서 — 한꺼번에 열기·1초 확인·깨우기로 빠르게 성공하는지",
        "ok": [
            r"확인 신호 — 소진 이어서 한 창 \d+초[^\n]* \(ISSUE-179\)",
            r"^소진 이어서 — [^\n]*→ (?:단추 누름|보냄 확인) \(ISSUE-179\)",
        ],
        "bad": [
            r"이어서 못 함 \(ISSUE-156\)[\s\S]*?기한 지남",   # '깨워 읽기' 줄의 것은 성공 때도 적혔다(ISSUE-240)
            r"^소진 이어서 — [^\n]*→ (?:실패|못 함|기한 지남)[^\n]*\(ISSUE-179\)",
            r"^소진 이어서 끝 — [^\n]*못 함 [1-9]\d*",
        ],
        "since": "2026-12-22",
    },
    126: {
        "what": "화면 확인: 오른쪽 세로 띠(Ctrl+Alt+B)와 설정 켜기 시 Chrome 그룹 작업표시줄 묶기가 되는지",
        "ok": [r"확인 신호 — .*\(ISSUE-126\)"],
        "bad": [],
        "since": "2026-12-18",
    },
    127: {
        "what": "화면 확인: 작업표시줄에서 매니저와 스킬 실행기가 Python 묶임 없이 따로 뜨고 고정되는지",
        "ok": [r"확인 신호 — .*\(ISSUE-127\)"],
        "bad": [],
        "since": "2026-12-18",
    },
    128: {
        "what": "화면 확인: 오른쪽 띠 한 줄에 번호·작업자·일·요청 아이콘(🔍🔀⌨❓⏸✍✅)이 보이는지",
        "ok": [r"확인 신호 — .*\(ISSUE-128\)"],
        "bad": [],
        "since": "2026-12-18",
    },
    129: {
        "what": "화면 확인: 오른쪽 [작업][할 일][미리보기] 탭 전환·트리 작업자·상태 합침·시작 URL 숨김이 맞는지",
        "ok": [r"확인 신호 — .*\(ISSUE-129\)"],
        "bad": [],
        "since": "2026-12-18",
    },
    130: {
        "what": "화면 확인: T·MR·PR 번호로 대화 제목이 자동 변경되고 이름 칸이 줄어 제목이 보이는지",
        "ok": [r"확인 신호 — .*\(ISSUE-130\)"],
        "bad": [],
        "since": "2026-12-18",
    },
    131: {
        "what": "화면 확인: 옛 대화를 열어도 띠·트리·현황판에 작업 대화와 👁 표시가 유지되는지",
        "ok": [r"확인 신호 — .*\(ISSUE-131\)"],
        "bad": [],
        "since": "2026-12-18",
    },
    132: {
        "what": "화면 확인: 엣지가 E(이름) 꼴로 보이고 멈춘 계정은 시각·멈춘 대화 제목이 보이는지",
        "ok": [r"확인 신호 — .*\(ISSUE-132\)"],
        "bad": [],
        "since": "2026-12-18",
    },
    133: {
        "what": "화면 확인: 전원(절전) 관리 대화상자·관리자 작업 설치(UAC)·잠 막는 것 목록이 뜨는지",
        "ok": [r"확인 신호 — .*\(ISSUE-133\)"],
        "bad": [],
        "since": "2026-12-18",
    },
    134: {
        "what": "화면 확인: 매니저를 다른 모니터로 옮기면 띠가 따라오고 닫힌 계정도 작업 대화 제목이 보이는지",
        "ok": [r"확인 신호 — .*\(ISSUE-134\)"],
        "bad": [],
        "since": "2026-12-18",
    },
    136: {
        "what": "화면 확인: 띠 전체보기/그룹별보기·Alt 단축키 안내·그룹 순서·우클릭 열기/닫기가 되는지",
        "ok": [r"확인 신호 — .*\(ISSUE-136\)"],
        "bad": [],
        "since": "2026-12-18",
    },
    137: {
        "what": "화면 확인: '작업' 탭에서 안 잡음·끝남·선생님 확인 칸과 3초 갱신 반응이 괜찮은지",
        "ok": [r"확인 신호 — .*\(ISSUE-137\)"],
        "bad": [r"^작업 탭 계산 느림\n\s*([2-9]\d\d|\d{4,})(\.\d+)?ms"],
        "since": "2026-12-25 07:24",   # 청소 멈칫·읽기 고리를 없앤 판부터(ISSUE-235·240)
    },
    138: {
        "what": "'작업' 탭 '완료로 적기' 저장소 작업표 반영·커밋",
        "ok": [
            r"^완료로 적기\n[\s\S]*?완료: ",
        ],
        "bad": [
            r"^완료로 적기\n[\s\S]*?오류: ",
        ],
        "since": "2026-12-18",
    },
    139: {
        "what": "화면 확인: 트리 '창' 칸 숫자·그룹 합계·나눔 막대 이동/저장·스크롤 렉이 없는지",
        "ok": [r"확인 신호 — .*\(ISSUE-139\)"],
        "bad": [r"^UI 멈춤\n[^\n]*? ([2-9]\d\d|\d{4,})(\.\d+)?ms"],
        "since": "2026-12-25 07:24",   # 청소 멈칫·읽기 고리를 없앤 판부터(ISSUE-235·240)
    },
    140: {
        "what": "화면 확인: 같은 대화에서 번호가 바뀌면 작업 칸·띠·자동 제목과 ❓ 물음 한 줄이 따라가는지",
        "ok": [r"확인 신호 — .*\(ISSUE-140\)"],
        "bad": [],
        "since": "2026-12-18",
    },
    141: {
        "what": "화면 확인: 끝낸 계정이 추천 새로·✅·일 없는 계정·제목 끝 ✅ 로 표시되는지",
        "ok": [r"확인 신호 — .*\(ISSUE-141\)"],
        "bad": [],
        "since": "2026-12-18",
    },
    142: {
        "what": "작업 탭 우클릭 '할 일 없는 계정에게 시키기' 맡기기 기록",
        "ok": [
            r"^맡기기\n[\s\S]*?성공 ",
        ],
        "bad": [
            r"^맡기기\n[\s\S]*?실패 ",
        ],
        "since": "2026-12-18",
    },
    143: {
        "what": "화면 확인: 작업 탭 머리줄=칸 숫자·💻/👀/🔀 분류·마우스 올릴 때 색 설명 풍선이 맞는지",
        "ok": [r"확인 신호 — .*\(ISSUE-143\)"],
        "bad": [],
        "since": "2026-12-18",
    },
    144: {
        "what": "화면 확인: 한자+오른쪽 Shift+~ 를 누르면 매니저 창이 앞으로 오는지",
        "ok": [r"확인 신호 — .*\(ISSUE-144\)"],
        "bad": [r"^단축키 등록 실패\n[\s\S]*?(?:app_switch|키 훅을 다시 걸지 못함)"],
        "since": "2026-12-18",
    },
    164: {
        "what": "일시 중지 일괄 닫기 단축키(Ctrl+Alt+W)·작업 탭 단추·도구 → 단축키 보기·바꾸기 저장",
        "ok": [r"확인 신호 — (?:일시 중지 닫기 단축키|단축키 창에서) .*\(ISSUE-164\)"],
        "bad": [r"^단축키 등록 실패\n[\s\S]*?close_paused"],
        "since": "2026-12-22",
    },
    181: {
        "what": "안티그래비티 로그인 감지가 남은 양 기록(quota_left)이 있는 계정의 날짜를 안 바꾸는지",
        "ok": [r"확인 신호 — 안티그래비티 로그인 — 남은 양 기록 있어 날짜 그대로.*\(ISSUE-181\)"],
        "bad": [],
        "since": "2026-12-22",
    },
    183: {
        "what": "자동 처리 실패 알림 띠 표시 · 하루 숫자 적기",
        "ok": [
            r"확인 신호 — 실패 알림 띠에 뜸: .+ \(ISSUE-183\)",
            r"확인 신호 — 하루 숫자 적음: .+ \(ISSUE-183\)",
        ],
        "bad": [],
        "since": "2026-12-23",
    },
    184: {
        "what": "띠에서 바로 답 보내기 성공 확인",
        "ok": [
            r"확인 신호 — 띠에서 답 보냄: .+ \(ISSUE-184\)",
        ],
        "bad": [],
        "since": "2026-12-23",
    },
    185: {
        "what": "한 줄로 일 지정하기 성공 확인",
        "ok": [
            r"확인 신호 — 한 줄로 맡김: .+ \(ISSUE-185\)",
        ],
        "bad": [],
        "since": "2026-12-23",
    },
    186: {
        "what": "줄 세우기와 지시서 맡김·검토 알림",
        "ok": [r"확인 신호 — 다음 차례 보냄: .+ \(ISSUE-186\)", r"확인 신호 — 지시서 끝남: .+ \(ISSUE-186\)"],
        "bad": [],
        "since": "2026-12-23",
    },
    188: {
        "what": "끝난 대화에 '다음'을 또 보내지 않음",
        "ok": [r"이어서 — 글 안 보냄"],
        "bad": [],
        "since": "2026-12-23",
    },
    215: {
        "what": "Ctrl+Alt+E — 긴 명령 결과도 대화에 들어가고, 입력 줄에 남은 글자에 안 걸림",
        "ok": [r"명령 창 결과 넣기\n\s*성공 .*\b[1-9]\d{3,}자"],
        "bad": [r"명령 창 결과 넣기\n\s*실패"],
        "since": "2026-12-24 15:15",
    },
    213: {
        "what": "선생님 말을 기다리는 대화('…라고 하시면 …할게요')에 '다음'을 안 보냄",
        "ok": [r"이어서 — 글 안 보냄\n[\s\S]*물음에 답을 기다림"],
        "bad": [],
        "since": "2026-12-24 14:00",
    },
    190: {
        "what": "다 쓴 창 한 번에 닫기",
        "ok": [r"확인 신호 — 창 한 번에 닫음: .+ \(ISSUE-190\)"],
        "bad": [],
        "since": "2026-12-23",
    },
    197: {
        "what": "세로줄에서 휴대폰 원격 켜기 · 켜 둔 동안 절전 막기",
        "ok": [r"확인 신호 — 원격 켬: 절전 막는 중 \(ISSUE-197\)"],
        "bad": [r"원격: 켜기 실패"],
        "since": "2026-12-23",
    },
    159: {
        "what": "직접 연 창이 새 탭으로 뜨고 옆에 Claude 탭이 있으면 그 탭을 보이는지",
        "ok": [r"확인 신호 — 새 탭 대신 Claude 탭을 보임: .+ \(ISSUE-159\)"],
        "bad": [],
        "since": "2026-12-24 17:30",
    },
    168: {
        "what": "매니저가 꺼지고 켜진 까닭이 기록에 남는지(까닭 없이 꺼지면 bad)",
        "ok": [r"매니저 켬 \(ISSUE-168\)\n\s+(?!지난번은 까닭 없이 꺼짐)"],
        "bad": [r"매니저 켬 \(ISSUE-168\)\n\s+지난번은 까닭 없이 꺼짐"],
        "since": "2026-12-24 17:30",
    },
    221: {
        "what": "VS Code 대화를 폰에 잇는 PC 에서 📱 단추가 까만 창 없이 절전만 막는지",
        "ok": [r"확인 신호 — VS Code 가 켜져 있는 동안 절전 막음 \(ISSUE-221\)"],
        "bad": [],
        "since": "2026-12-24 17:00",
    },
    216: {
        "what": "원격 명령 창이 처음 묻고 기다리면 '켜짐'이라 하지 않고 그 창을 앞에 띄우는지",
        "ok": [r"확인 신호 — 원격 물음에 답하셔서 켜짐 \(ISSUE-216\)"],
        "bad": [],
        "since": "2026-12-24 16:00",
    },
    199: {
        "what": "세로줄 이름을 작업표에서 맡은 일 번호로",
        "ok": [r"확인 신호 — 세로줄 맡은 일: .+ \(ISSUE-199\)"],
        "bad": [],
        "since": "2026-12-23",
    },
    198: {
        "what": "답이 끝나면 다음 계정으로 자동 잇기",
        "ok": [
            r"확인 신호 — 다음 계정으로 이음: .+ \(ISSUE-198\)",
        ],
        "bad": [],
        "since": "2026-12-23",
    },
    209: {
        "what": "답이 끝난 가려진 창을 앞으로 꺼내지 않고 다시 그려 읽는지",
        "ok": [r"확인 신호 — 앞으로 안 꺼내고 다시 읽음: .+ \(ISSUE-209\)"],
        "bad": [r"앞으로 안 꺼내고 다시 읽기 \(ISSUE-209\)\s+[^\n]*(오류|못 읽음)"],
        "since": "2026-12-24",
    },
    205: {
        "what": "윈도우 알림을 소리 끔 표시로 띄우는지(소리 나는 옛 방식으로 안 돌아가는지)",
        "ok": [r"확인 신호 — 소리 끔 표시로 알림 띄움 \(ISSUE-205\)"],
        "bad": [r"트레이 알림 못 띄움 \(ISSUE-205\)"],
        "since": "2026-12-24",
    },
    206: {
        "what": "이어서 하려고 연 창의 로그인이 풀렸으면 6분 기다리지 않고 바로 알리는지",
        "ok": [r"확인 신호 — 로그인 풀린 창 바로 알림: .+ \(ISSUE-206\)"],
        "bad": [],
        "since": "2026-12-24",
    },
    207: {
        "what": "보내는 중에 선생님이 다른 창을 쓰면 실패로 끝내지 않고 기다렸다 다시 보내는지",
        "ok": [r"확인 신호 — 끼어들어 멈춘 글 다시 보냄: .+ \(ISSUE-207\)"],
        "bad": [r"^맡기기\n[\s\S]*?보내는 중에 다른 창으로 넘어감"],
        "since": "2026-12-24",
    },
    202: {
        "what": "시키고 난 뒤 브라우저 자동 열기·보내기·이름 바꾸기가 선생님 화면을 빼앗지 않는지",
        "ok": [r"확인 신호 — 조용히 엶: .+ \(ISSUE-202\)", r"막힘 — .+ \(ISSUE-202\)"],
        "bad": [r"화면 앞 \(ISSUE-202\)\s+열기 .+ ([3-9]|\d{2,})\.\d초",
                r"화면 앞 \(ISSUE-202\)\s+(보내기|이름) .+ ([3-9]\d|\d{3,})\.\d초"],
        "since": "2026-12-24",
    },
    201: {
        "what": "설정 저장·창 동기화·새 판 code_check 가 화면을 오래 멈추지 않는지",
        "ok": [r"확인 신호 — 모아 저장 빠름: \d+ms \(ISSUE-201\)", r"확인 신호 — 대화로 가는 동안 안 멈춤: .+ \(ISSUE-201\)"],
        "bad": [r"현황판 ([5-9]\d{3}|\d{5,})(\.\d+)?ms",   # '가기'가 화면 스레드에서 21초 기다리던 것
                r"모아 저장 ([2-9]\d\d|\d{4,})(\.\d+)?ms",
                r"창 동기화 ([2-9]\d\d|\d{4,})(\.\d+)?ms",
                r"code_check ([2-9]\d\d|\d{4,})(\.\d+)?ms"],
        "since": "2026-12-25 07:24",   # 청소 멈칫·읽기 고리를 없앤 판부터(ISSUE-235·240)
    },
    211: {
        "what": "일괄 닫기(다 쓴 창) — 단추의 수만큼 닫고, 남긴 까닭을 알림",
        "ok": [r"확인 신호 — 다 쓴 창 \d+개 닫음 · 남긴 창 .+ \(ISSUE-211\)"],
        "bad": [],
        "since": "2026-12-24",
    },
    212: {
        "what": "이어서 줄이 매니저를 다시 켜도 안 사라짐",
        "ok": [r"확인 신호 — 다시 켠 뒤 남은 이어서 \d+개 마저 엶 \(ISSUE-212\)"],
        "bad": [],
        "since": "2026-12-24",
    },
    196: {
        "what": "뒤에 뜬 확인 창을 띠 옆 맨 위로 · 띠에서 묻지 않고 이어서",
        "ok": [r"확인 신호 — 뒤에 뜬 확인 창을 앞으로: .+ \(ISSUE-196\)",
               r"확인 신호 — 띠에서 묻지 않고 이어서: .+ \(ISSUE-196\)",
               r"확인 신호 — 끝난 계정 새 대화로 열기: .+ \(ISSUE-196\)"],
        "bad": [],
        "since": "2026-12-23",
    },
    195: {
        "what": "작업반장이 명령으로 계정의 다음 차례에 일 넣기",
        "ok": [r"확인 신호 — 명령으로 다음 차례 넣음: .+ \(ISSUE-195\)"],
        "bad": [],
        "since": "2026-12-23",
    },
    194: {
        "what": "병합되면 기다리던 계정에 저절로 알리기",
        "ok": [r"확인 신호 — 병합 알림 넣음: .+ \(ISSUE-194\)"],
        "bad": [],
        "since": "2026-12-23",
    },
    193: {
        "what": "띠 글자·폭을 PC 마다 바꾸기 · 창 켜짐 표시",
        "ok": [r"확인 신호 — 띠 모양: .+ \(ISSUE-193\)"],
        "bad": [],
        "since": "2026-12-23",
    },
    192: {
        "what": "Ctrl+Alt 를 누르고 있으면 명령 창 번호표",
        "ok": [r"확인 신호 — Ctrl\+Alt 번호표 띄움 \(ISSUE-192\)"],
        "bad": [],
        "since": "2026-12-23",
    },
    191: {
        "what": "복사해 실행한 명령의 결과를 그 대화 입력칸에",
        "ok": [r"확인 신호 — 명령 창 결과 넣음: .+ \(ISSUE-191\)"],
        "bad": [r"^명령 창 결과 넣기\n\s+실패"],
        "since": "2026-12-23",
    },
    187: {
        "what": "풀리면 저절로 이어서·끝난 창 닫기·매니저 되살림",
        "ok": [
            r"확인 신호 — 저절로 이어서: .+ \(ISSUE-187\)",
            r"확인 신호 — 끝난 창 닫아 자리 비움: .+ \(ISSUE-187\)",
            r"확인 신호 — 매니저 되살림 \(ISSUE-187\)",
        ],
        "bad": [],
        "since": "2026-12-23",
    },
    147: {
        "what": "화면 확인: (코드 전) 프로젝트 ID 고정·이름 정확히 일치 우선·겹치면 건너뜀·확인 창 프로젝트 이름 표시",
        "ok": [r"확인 신호 — .*\(ISSUE-147\)"],
        "bad": [],
        "since": "2026-12-19",
    },
    148: {
        "what": "화면 확인: 작업표시줄에서 Chrome+Edge 같은 단추(또는 Edge 끼리)·자동화 창 회색 '기' 묶임·흰 아이콘 없는지",
        "ok": [r"확인 신호 — .*\(ISSUE-148\)"],
        "bad": [],
        "since": "2026-12-19",
    },
    151: {
        "what": "문제 신고 단축키·현황판 API 묶음 저장",
        "ok": [r"확인 신호 — 문제 신고 묶음 .*\(ISSUE-151\)"],
        "bad": [],
        "since": "2026-12-19",
    },
    166: {
        "what": "띠에서 소진 창이 ⏸(풀리는 시각)로 — 제목에 MR·검토가 있어도, '⚠ 90% 사용' 경고는 ⏸ 아님, 투자 계정 번호",
        "ok": [r"확인 신호 — 띠 소진: ⏸[1-9]\d* .*\(ISSUE-166\)"],
        "bad": [],
        "since": "2026-12-20",
    },
    152: {
        "what": "화면 확인: 매니저 한 시간 동안 scan_done·monitor UI 멈춤이 200ms를 넘지 않는지",
        "ok": [],
        "bad": [r"(scan_done|monitor) ([2-9]\d\d|\d{4,})(\.\d+)?ms"],
        "since": "2026-12-25 07:24",   # 청소 멈칫·읽기 고리를 없앤 판부터(ISSUE-235·240)
    },
    225: {
        "what": "답 카드에 한 일·하실 일을 먼저 보임(답 전체는 눌러서)",
        "ok": [r"확인 신호 — 답 카드에 하실 일 먼저 보임 \(ISSUE-225\)"],
        "bad": [],
        "since": "2026-12-24",
    },
    226: {
        "what": "앞 크롬 창 닫기 단축키(Ctrl+Alt+Backspace)",
        "ok": [r"확인 신호 — 단축키로 앞 창 닫음 \(ISSUE-226\)"],
        "bad": [r"^단축키 등록 실패\n[\s\S]*?close_front"],
        "since": "2026-12-24",
    },
    227: {
        "what": "🤖 대신 확인 — 맞는 시험을 뒤에서 돌리고 카드에 결과",
        "ok": [r"확인 신호 — 대신 확인 \S+: (?:passed|failed) .*\(ISSUE-227\)"],
        "bad": [r"확인 신호 — 대신 확인 \S+: error", r"^대신 확인 준비 실패 \(ISSUE-227\)"],
        "since": "2026-12-25",
    },
    228: {
        "what": "답 카드의 명령 상자 '▶ 대신 돌리기'",
        "ok": [r"확인 신호 — 답 카드에서 명령 대신 돌리기 시작 \(ISSUE-228\)"],
        "bad": [],
        "since": "2026-12-25",
    },
    229: {
        "what": "끝난 대화를 새 일 받기로 열고 못 읽던 창을 다시 읽음",
        "ok": [r"확인 신호 — (?:끝난 줄에서 새 대화 열기|못 읽던 창 다시 읽음): .+ \(ISSUE-229\)"],
        "bad": [],
        "since": "2026-12-25",
    },
    299: {
        "what": "끝난 줄을 누르면 그 대화가 그대로 열리고, 세로줄에서 일을 멈추는지",
        "ok": [r"확인 신호 — (?:끝난 대화 그대로 엶|일 멈춤): .+ \(ISSUE-299\)"],
        "bad": [r"일 멈춤 — 응답 중지 못 누름"],
        "since": "2027-01-02",
    },
    230: {
        "what": "명령 대신 돌리기를 반중력이",
        "ok": [r"^코드 블록 실행\n[^\n]*\(반중력[^\n]*→ 종료 0 · 성공"],
        "bad": [r"^코드 블록 실행\n[^\n]*\(반중력[^\n]* · 실패\("],
        "since": "2026-12-25",
    },
    161: {
        "what": "'소진된 것 모두 이어서' 단추가 다른 계정이 이어받은 일을 빼는지",
        "ok": [r"확인 신호 — 손뗌: .+ 이어받음.* \(ISSUE-161\)"],
        "bad": [],
        "since": "2026-12-26",
    },
    254: {
        "what": "담당·스킬 한 화면이 읽히고, 스킬을 붙여 맡기거나 드라이브에 담는지",
        "ok": [r"확인 신호 — (?:담당·스킬 탭: 담당 [1-9]|스킬 붙여 맡김: |스킬 드라이브에 담음: ).* \(ISSUE-254\)"],
        "bad": [],
        "since": "2026-12-26",
    },
    253: {
        "what": "폰으로 깨우면 원격이 저절로 켜지고, 다시 켜질 때 잠들지 않는지",
        "ok": [r"확인 신호 — (?:폰으로 깨어나 원격 켬|폰 쓰임 없어 절전 허락|다시 켜기 전 손 안 댄 시간 0 으로) \(ISSUE-253\)"],
        "bad": [],
        "since": "2026-12-26 08:50",
    },
    252: {
        "what": "화면이 멈춘 바퀴를 한 시간마다 세고 어느 단계인지 남기는지",
        "ok": [r"확인 신호 — (?:한 시간|\d+분 동안) 화면 멈춤: 200ms 넘음 \d+번 · 최대 \d+ms · 가장 잦은 단계 .+ \(ISSUE-252\)"],
        "bad": [],
        "since": "2026-12-26 08:50",
    },
    251: {
        "what": "노는 계정에 검토 맡기기 · 다른 그룹에 보내기",
        "ok": [r"확인 신호 — (?:검토 맡김|다른 그룹에 보냄): .+ → .+ \(ISSUE-251\)"],
        "bad": [],
        "since": "2026-12-26 08:50",
    },
    250: {
        "what": "세로줄 맨 위 두 번 누르기 · 답 온 줄 표시",
        "ok": [r"확인 신호 — (?:세로줄 맨 위 더블클릭 → 매니저 창|답 옴 표시: .+) \(ISSUE-250\)"],
        "bad": [],
        "since": "2026-12-26 08:50",
    },
    298: {
        "what": "웹 읽기 허용 창('이 웹사이트에서 항상 허용')을 눌러 주는지",
        "ok": [r"확인 신호 — 웹 읽기 허용: .+ \(ISSUE-298\)"],
        "bad": [],
        "since": "2027-01-02 18:00",
    },
    249: {
        "what": "처음 보는 권한 문구도 '모두 허용'이면 누르는지",
        "ok": [r"확인 신호 — 새 문구 권한 허용: .+ · .+ \(ISSUE-249\)"],
        "bad": [],
        "since": "2026-12-26 08:50",
    },
    247: {
        "what": "할 일을 답 카드 단추·Ctrl+Alt+M 로 반중력에 맡겨 결과를 받는지",
        "ok": [r"확인 신호 — 시험 맡기기 끝: .+ — 해 봄 .+ \(ISSUE-241\)"],
        "bad": [r"확인 신호 — 시험 맡기기 끝: .+ — 못 함"],
        "since": "2026-12-26 05:50",
    },
    246: {
        "what": "끝난 답에 적힌 선생님 할 일이 세로줄에 보이고, 이미 합쳐진 부탁은 빠지는지",
        "ok": [r"확인 신호 — (?:끝난 답에서 선생님 할 일 보임|끝난 부탁 뺌|할 일 했음 누름): .+ \(ISSUE-246\)"],
        "bad": [],
        "since": "2026-12-26",
    },
    244: {
        "what": "맡기기·답 보내기·이름 바꾸기 동안 매니저 화면이 살아 있는지(가장 오래 멈춘 시간 0.5초 아래)",
        "ok": [r"확인 신호 — .+ 동안 화면 안 멈춤: .+ 화면 최대 [1-4]?\d{1,2}ms \(ISSUE-244\)"],
        "bad": [r"확인 신호 — .+ 동안 화면 안 멈춤: .+ 화면 최대 (?:[5-9]\d\d|\d{4,})ms"],
        "since": "2026-12-25",
    },
    243: {
        "what": "바뀐 창·앞 창을 먼저 읽고, 새 일 적는 화면은 프로젝트 이름으로 계속 보이는지",
        "ok": [r"확인 신호 — (?:먼저 읽음: |새 일 시작하는 곳: |주소를 못 넣어 한 번 더).+ \(ISSUE-243\)"],
        "bad": [],
        "since": "2026-12-25",
    },
    242: {
        "what": "웹 작업자가 못 하는 일을 이 PC 의 코덱스가 이어받기",
        "ok": [r"확인 신호 — 이어받기 끝: .+ \(ISSUE-242\)"],
        "bad": [r"확인 신호 — 이어받기 안 됨"],
        "since": "2026-12-25",
    },
    241: {
        "what": "작업자가 못 해 본 시험을 반중력이 대신",
        "ok": [r"확인 신호 — 시험 맡기기 끝: .+ — 해 봄 .+ \(ISSUE-241\)"],
        "bad": [r"확인 신호 — 시험 맡기기 끝: .+ — 못 함"],
        "since": "2026-12-25",
    },
    240: {
        "what": "붙여 넣은 명령 묶음의 마지막 줄이 Enter 를 기다려도 앞줄 결과를 먼저 넣는지",
        "ok": [r"확인 신호 — 마지막 줄이 Enter 를 기다려 앞 결과 먼저: .+ \(ISSUE-240\)"],
        "bad": [],
        "since": "2026-12-25",
    },
    239: {
        "what": "총괄이 물은 상담의 답은 선생님 할 일에서 뺌",
        "ok": [r"확인 신호 — 상담 답은 총괄 몫으로: .+ \(ISSUE-239\)"],
        "bad": [],
        "since": "2026-12-25",
    },
    238: {
        "what": "'계속'을 눌러야 이어지는 끊긴 답을 끝남으로 적은 기록 고침",
        "ok": [r"확인 신호 — 끊긴 답인데 끝남으로 적힌 기록 고침: .+ \(ISSUE-238\)"],
        "bad": [],
        "since": "2026-12-25",
    },
    237: {
        "what": "답을 못 읽은 대화도 작업표에 완료면 끝난 일로",
        "ok": [r"확인 신호 — 작업표로 끝난 일 알아봄: .+ \(ISSUE-237\)"],
        "bad": [],
        "since": "2026-12-25",
    },
    232: {
        "what": "세로줄 그룹 제목 아래 '지금 하는 일' 줄",
        "ok": [r"확인 신호 — 그룹이 지금 하는 일 \d+줄 — .+ \(ISSUE-232\)"],
        "bad": [],
        "since": "2026-12-25",
    },
    257: {
        "what": "메모리가 모자라면 알리고, 일 안 하는 창을 골라 한 번에 닫기",
        "ok": [r"확인 신호 — 일 안 하는 창 닫음: \d+개 .+ \(ISSUE-257\)",
               r"확인 신호 — 메모리 모자람 알림: \d+% · 닫을 만한 창 \d+개 \(ISSUE-257\)"],
        "bad": [],
        "since": "2026-12-26",
    },
    258: {
        "what": "저절로 자리를 비울 때도 부탁·합치기 기다림이 남은 창은 닫지 않기",
        "ok": [r"확인 신호 — 자리 비우기 — 부탁이 남아 안 닫음: .+ \(ISSUE-258\)"],
        "bad": [],
        "since": "2026-12-26",
    },
    259: {
        "what": "'하나씩 이어서'에서 부탁이 남은 창은 열어 두고 다음 계정으로",
        "ok": [r"확인 신호 — 하나씩 이어서 — 부탁이 남아 열어 둠: .+ \(ISSUE-259\)"],
        "bad": [],
        "since": "2026-12-26",
    },
    260: {
        "what": "창을 닫아도 할 일이 세로줄에 남고, 대화를 열거나 했음으로 뺄 수 있는지",
        "ok": [
            r"확인 신호 — 창을 닫아도 할 일 남김: .+ \(ISSUE-260\)",
            r"확인 신호 — 닫힌 창의 할 일에서 대화 열기: .+ \(ISSUE-260\)",
        ],
        "bad": [],
        "since": "2026-12-26",
    },
    261: {
        "what": "메모리가 모자라면 세로줄에 남긴 부탁 창도 닫기",
        "ok": [r"확인 신호 — 메모리가 모자라 부탁 남은 창도 닫음: \d+개 — 할 일은 세로줄에 \(ISSUE-261\)"],
        "bad": [],
        "since": "2026-12-26",
    },
    262: {
        "what": "날짜가 적힌 주간 한도 안내를 풀리는 날짜로 기록",
        "ok": [r"확인 신호 — 날짜가 적힌 한도 알아봄: .+ — .+까지 \(ISSUE-262\)"],
        "bad": [],
        "since": "2026-12-26",
    },
    264: {
        "what": "다시 켤 때 새 판이 절전 막기를 잡은 뒤에 앞 판이 끝남",
        "ok": [r"확인 신호 — 절전 막기 넘겨줌 — \d+ms 뒤 새 판이 잡음 \(ISSUE-264\)"],
        "bad": [r"절전 막기 못 넘겨줌 \(ISSUE-264\)"],
        "since": "2026-12-26",
    },
    267: {
        "what": "메모리 자리가 나서 보류한 계정을 자동으로 이어서 했는지",
        "ok": [r"메모리 자리 나서 이어 감: .+ · \d+분 기다림",
               r"메모리 자리 만들려고 다 끝난 창 \d+개 닫음 → .+ 이어 감"],
        "bad": [],
        "since": "2026-12-27",
    },
    270: {
        "what": "맡기는 글을 붙인 뒤 다른 창으로 가셔도 그 자리에서 단추로 보내는지",
        "ok": [r"확인 신호 — 앞 창이 바뀌어도 단추로 보냄 \(ISSUE-270\)"],
        "bad": [r"글을 못 넣음 · 붙인 뒤 다른 창으로 넘어감"],
        "since": "2026-12-27",
    },
    272: {
        "what": "안내 팝업이 화면 왼쪽 아래에 뜸",
        "ok": [r"확인 신호 — 안내를 왼쪽 아래에 띄움 \(ISSUE-272\)"],
        "bad": [],
        "since": "2026-12-27",
    },
    273: {
        "what": "세로줄에서 열린·닫힌 답할 일을 바로 치움",
        "ok": [r"확인 신호 — 세로줄에서 바로 치움: .+ \(ISSUE-273\)"],
        "bad": [],
        "since": "2026-12-27",
    },
}


@dataclass(frozen=True)
class LogEntry:
    source: str
    time: str  # "YYYY-MM-DD HH:MM:SS"
    text: str


@dataclass(frozen=True)
class CheckResult:
    issue: int
    what: str
    status: str
    since: str
    ok_count: int
    bad_count: int
    last_time: str
    last_sample: str
    last_bad_time: str = ""
    last_bad_sample: str = ""
    recovered_count: int = 0      # 도중에 실패했지만 스스로 다시 해서 된 것(156·157)
    ok_after_bad: int = 0         # 마지막 오류 뒤로 된 횟수


def default_data_dir() -> Path:
    """skill_env.data_dir 기준 데이터 폴더. 위임 계정 환경에서 USERPROFILE 이 바뀐 경우만 실제 홈 폴백."""
    shared = next(
        p / "_shared" for p in Path(__file__).resolve().parents
        if (p / "_shared" / "skill_env.py").is_file()
    )
    if str(shared) not in sys.path:
        sys.path.insert(0, str(shared))
    from skill_env import data_dir

    primary = data_dir(SKILL)
    if any((primary / name).is_file() for name in ("automation.log", "timing.log", "error.log")):
        return primary
    home_drive = os.environ.get("HOMEDRIVE", "")
    home_path = os.environ.get("HOMEPATH", "")
    if home_drive and home_path and not os.environ.get("MY_SKILLS_DATA_DIR"):
        fallback = Path(home_drive + home_path) / "Documents" / "my-skills-data" / SKILL
        if any((fallback / name).is_file() for name in ("automation.log", "timing.log", "error.log")):
            return fallback
    return primary


def _short_snippet(text: str, limit: int = SAMPLE_LIMIT) -> str:
    """개인정보·긴 로그 노출을 막기 위해 이메일을 가리고 앞부분 짧은 문자열만 남긴다."""
    clean = re.sub(r"[\w.+-]+@[\w.-]+\.\w+", "<계정>", text)
    clean = re.sub(r"[\r\n\t|]+", " ", clean).strip()
    clean = re.sub(r"\s{2,}", " ", clean)
    if len(clean) <= limit:
        return clean
    return clean[:limit]


def _normalize_iso_time(value: str) -> str:
    if not value:
        return ""
    m = re.match(r"^(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2}:\d{2})", value.strip())
    if m:
        return f"{m.group(1)} {m.group(2)}"
    return value.strip()[:19]


def parse_bracket_log(path: Path, source: str) -> list[LogEntry]:
    """`[YYYY-MM-DD HH:MM:SS] 제목` + 이어지는 줄 형식의 로그를 항목별로 묶는다."""
    if not path.is_file():
        return []
    entries: list[LogEntry] = []
    cur_time = ""
    cur_lines: list[str] = []

    def flush() -> None:
        if cur_time:
            entries.append(LogEntry(source=source, time=cur_time, text="\n".join(cur_lines).strip()))

    try:
        raw = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    for line in raw.splitlines():
        m = HEADER_RE.match(line)
        if m:
            flush()
            cur_time = m.group(1)
            cur_lines = [m.group(2)] if m.group(2) else []
        elif cur_time:
            cur_lines.append(line)
    flush()
    return entries


def parse_events_jsonl(diag_dir: Path) -> list[LogEntry]:
    """diagnostics/events.jsonl* 파일을 시간순에 가깝게 읽어 LogEntry 목록으로 돌려준다."""
    if not diag_dir.is_dir():
        return []
    files = sorted(diag_dir.glob("events*.jsonl*"), key=lambda p: p.name, reverse=True)
    entries: list[LogEntry] = []
    for path in files:
        if not path.is_file():
            continue
        try:
            raw = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for line in raw.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            if not isinstance(rec, dict):
                continue
            t = _normalize_iso_time(str(rec.get("time") or ""))
            event = str(rec.get("event") or "")
            if not t or not event:
                continue
            rest = {k: v for k, v in rec.items() if k != "time"}
            text = f"{event} {json.dumps(rest, ensure_ascii=False, separators=(',', ':'))}"
            entries.append(LogEntry(source=f"diagnostics/{path.name}", time=t, text=text))
    return entries


def load_entries(root: Path) -> list[LogEntry]:
    """automation.log, timing.log, error.log, diagnostics/events.jsonl* 를 읽어 시각순 정렬한다."""
    entries = (
        parse_bracket_log(root / "automation.log", "automation.log")
        + parse_bracket_log(root / "timing.log", "timing.log")
        + parse_bracket_log(root / "timing.log.1", "timing.log.1")
        + parse_bracket_log(root / "error.log", "error.log")
        + parse_events_jsonl(root / "diagnostics")
    )
    entries.sort(key=lambda e: e.time)
    return entries


def _match_any(patterns: list[re.Pattern[str]], text: str) -> bool:
    return any(p.search(text) for p in patterns)


def _match_snippet(patterns: list[re.Pattern[str]], entry: LogEntry) -> str:
    for p in patterns:
        m = p.search(entry.text)
        if m:
            matched = m.group(0)
            lines = [ln.strip() for ln in matched.splitlines() if ln.strip()]
            if len(lines) >= 2:
                title = lines[0]
                tail = lines[-1]
                # ' — ' 뒤 핵심 결과 문구가 있으면 우선 보여 주고 계정 이름은 가린다.
                if " — " in tail:
                    tail = tail.split(" — ", 1)[1]
                return _short_snippet(f"{title}: {tail}")
            return _short_snippet(matched)
    return _short_snippet(entry.text)


def _outcome_identity(text: str) -> str:
    match = re.search(r"(?:실패|성공)\s+([^\n·]+?)(?:\s+[—–-]\s*|\s*$)", text)
    return match.group(1).strip() if match else ""


def _conversation_key(text: str) -> str:
    match = re.search(r"(?:claude\.ai/chat/|chatgpt\.com/c/)([\w-]+)", text)
    return match.group(1) if match else ""


def _within_two_minutes(first: LogEntry, second: LogEntry) -> bool:
    from datetime import datetime
    try:
        delta = (datetime.strptime(second.time, "%Y-%m-%d %H:%M:%S")
                 - datetime.strptime(first.time, "%Y-%m-%d %H:%M:%S")).total_seconds()
        return 0 <= delta <= 120
    except ValueError:
        return False


def _is_recovered(issue: int, bad: LogEntry, later: list[LogEntry], events: list[tuple[LogEntry, bool]]) -> bool:
    for success in later:
        if not _within_two_minutes(bad, success):
            continue
        if issue == 156:
            identity = _outcome_identity(bad.text)
            if identity and identity == _outcome_identity(success.text):
                return True
        elif issue == 157:
            bad_chat, success_chat = _conversation_key(bad.text), _conversation_key(success.text)
            next_event = next(((entry, is_ok) for entry, is_ok in events if entry.time > bad.time), None)
            if (bad_chat and bad_chat == success_chat) or (next_event and next_event[0] is success and next_event[1]):
                return True
    return False


def evaluate_issue(issue: int, spec: dict[str, object], entries: list[LogEntry]) -> CheckResult:
    what = str(spec.get("what") or "")
    since = str(spec.get("since") or "")
    ok_raw = list(spec.get("ok") or [])
    bad_raw = list(spec.get("bad") or [])
    ok_pats = [re.compile(str(x)) for x in ok_raw]
    bad_pats = [re.compile(str(x)) for x in bad_raw]

    if not ok_pats:
        bad_hits = [e for e in entries if e.time[:len(since)] >= since and _match_any(bad_pats, e.text)]
        last_bad = bad_hits[-1] if bad_hits else None
        return CheckResult(
            issue=issue,
            what=what,
            status=STATUS_UNDEF,
            since=since,
            ok_count=0,
            bad_count=len(bad_hits),
            last_time=last_bad.time if last_bad else "",
            last_sample=_match_snippet(bad_pats, last_bad) if last_bad else "",
            last_bad_time=last_bad.time if last_bad else "",
            last_bad_sample=_match_snippet(bad_pats, last_bad) if last_bad else "",
        )

    ok_hits: list[LogEntry] = []
    all_bad: list[LogEntry] = []
    for entry in entries:
        if since and entry.time[:len(since)] < since:
            continue
        if bad_pats and _match_any(bad_pats, entry.text):
            all_bad.append(entry)
        elif _match_any(ok_pats, entry.text):
            ok_hits.append(entry)

    bad_hits = []
    recovered_count = 0
    events = sorted([(entry, False) for entry in all_bad] + [(entry, True) for entry in ok_hits],
                    key=lambda item: item[0].time)
    for bad in all_bad:
        later = [entry for entry in ok_hits if entry.time > bad.time]
        if issue in (156, 157) and _is_recovered(issue, bad, later, events):
            recovered_count += 1
        else:
            bad_hits.append(bad)

    if bad_hits:
        last_bad = bad_hits[-1]
        return CheckResult(
            issue=issue,
            what=what,
            status=STATUS_BAD,
            since=since,
            ok_count=len(ok_hits),
            bad_count=len(bad_hits),
            last_time=last_bad.time,
            last_sample=_match_snippet(bad_pats, last_bad),
            last_bad_time=last_bad.time,
            last_bad_sample=_match_snippet(bad_pats, last_bad),
            recovered_count=recovered_count,
            ok_after_bad=sum(entry.time > last_bad.time for entry in ok_hits),
        )
    if ok_hits:
        last_ok = ok_hits[-1]
        return CheckResult(
            issue=issue,
            what=what,
            status=STATUS_OK,
            since=since,
            ok_count=len(ok_hits),
            bad_count=0,
            last_time=last_ok.time,
            last_sample=_match_snippet(ok_pats, last_ok),
            recovered_count=recovered_count,
        )
    return CheckResult(
        issue=issue,
        what=what,
        status=STATUS_NONE,
        since=since,
        ok_count=0,
        bad_count=0,
        last_time="",
        last_sample="",
    )


def run_checks(root: Path, issues: list[int] | None = None,
               signals: dict[int, dict[str, object]] | None = None) -> list[CheckResult]:
    table = SIGNALS if signals is None else signals
    entries = load_entries(root)
    keys = sorted(table) if not issues else [i for i in issues if i in table]
    return [evaluate_issue(i, table[i], entries) for i in keys]


def summarize(results: list[CheckResult]) -> dict[str, int]:
    counts = {STATUS_OK: 0, STATUS_BAD: 0, STATUS_NONE: 0, STATUS_UNDEF: 0}
    for r in results:
        counts[r.status] = counts.get(r.status, 0) + 1
    return counts


def format_count(r: CheckResult) -> str:
    if r.status == STATUS_UNDEF:
        return f"bad {r.bad_count}" if r.bad_count else "-"
    count = f"ok {r.ok_count} / bad {r.bad_count}" if r.bad_count else str(r.ok_count)
    if r.bad_count:
        count += f" · 마지막 오류 뒤로 된 횟수 {r.ok_after_bad}"
    if r.recovered_count:
        count += f" · 스스로 다시 해서 됨 {r.recovered_count}"
    return count


def format_table(results: list[CheckResult]) -> str:
    s = summarize(results)
    lines = [
        f"요약: {STATUS_OK} {s[STATUS_OK]} · {STATUS_BAD} {s[STATUS_BAD]} · {STATUS_NONE} {s[STATUS_NONE]} · {STATUS_UNDEF} {s[STATUS_UNDEF]}",
        f"{'이슈':<10} {'판정':<6} {'횟수':<14} {'마지막 시각':<19} {'설명 / 앞 40자'}",
        "-" * 96,
    ]
    for r in results:
        note = r.what
        if r.status == STATUS_BAD and r.last_bad_sample:
            note += f" [오류: {r.last_bad_sample}]"
        elif r.status == STATUS_UNDEF and r.last_bad_sample:
            note += f" [경고: {r.last_bad_sample}]"
        lines.append(
            f"ISSUE-{r.issue:03d}  {r.status:<6} {format_count(r):<14} {(r.last_time or '-'):<19} {note}"
        )
    return "\n".join(lines)


def format_markdown(results: list[CheckResult]) -> str:
    s = summarize(results)
    lines = [
        f"# 실제 확인 기록 판정 (ISSUE-150)",
        "",
        f"요약: **{STATUS_OK} {s[STATUS_OK]} · {STATUS_BAD} {s[STATUS_BAD]} · {STATUS_NONE} {s[STATUS_NONE]} · {STATUS_UNDEF} {s[STATUS_UNDEF]}**",
        "",
        "| 이슈 | 설명 | 판정 | 횟수 | 마지막 시각 | 비고(앞 40자) |",
        "|---|---|---|---|---|---|",
    ]
    for r in results:
        note = r.last_bad_sample if r.bad_count else r.last_sample
        note = _short_snippet(note) if note else "-"
        what = _short_snippet(r.what, limit=120)
        lines.append(
            f"| ISSUE-{r.issue:03d} | {what} | {r.status} | {format_count(r)} | {r.last_time or '-'} | {note} |"
        )
    return "\n".join(lines)


def parse_issue_arg(value: str) -> int:
    m = re.search(r"(\d+)", value)
    if not m:
        raise argparse.ArgumentTypeError(f"이슈 번호를 알 수 없습니다: {value}")
    return int(m.group(1))


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data-dir", type=Path, default=None, help="로그가 있는 데이터 폴더")
    ap.add_argument("--issue", type=parse_issue_arg, default=None, help="이슈 번호 하나만 검사")
    ap.add_argument("--json", action="store_true", help="JSON 으로 출력")
    ap.add_argument("--md", action="store_true", help="마크다운 표로 출력")
    args = ap.parse_args(argv)

    root = args.data_dir if args.data_dir is not None else default_data_dir()
    issues = [args.issue] if args.issue is not None else None
    if args.issue is not None and args.issue not in SIGNALS:
        print(f"SIGNALS 에 없는 이슈입니다: ISSUE-{args.issue:03d}", file=sys.stderr)
        return 2
    results = run_checks(root, issues=issues)
    if args.json:
        payload = {
            "summary": summarize(results),
            "results": [asdict(r) for r in results],
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    elif args.md:
        print(format_markdown(results))
    else:
        print(format_table(results))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
