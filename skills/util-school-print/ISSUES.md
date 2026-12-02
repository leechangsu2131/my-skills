# util-school-print 이슈 로그

> 이 스킬에서 생긴 문제와 해결 과정, 진행 중인 일, 할 일을 기록한다.
> 새 항목은 해당 절의 맨 위에 추가하고, 해결되면 '🟢 해결됨'으로 옮긴다. 양식은 맨 아래 주석 참고.
> 2026-11-18 문서 정리 때 기존 `TROUBLESHOOTING.md` 내용을 그대로 옮겨 왔다.

## 🔵 진행 중

_없음_

## 📌 백로그

_없음_

## 🟢 해결됨

### 한글 자동화 '접근 허용' 확인 창 — 보안 모듈 등록 (2026-12-02, classmanage-semester-grading 에서 확인)
- **상태**: 🟢 해결 (2026-12-02, 원인 확인)
- **증상**: 한글 COM(`HWPFrame.HwpObject`)으로 파일을 열거나 저장할 때마다 '접근 허용' 창이 뜸. `RegisterModule("FilePathCheckDLL", "FilePathCheckerModule")` 을 불러도 그대로.
- **원인**: 이 PC 레지스트리 `HKCU\Software\HNC\HwpAutomation\Modules` 에 `FilePathCheckerModule` 값(dll 경로)이 없었음. `RegisterModule` 은 등록된 값을 찾아 쓰는 것이라 값이 없으면 효과가 없다.
- **해결/조치**: 한컴 공식 예제 `FilePathCheckerModuleExample.dll`(교사 OneDrive `25. 프로그램\hwp2pdf_v2.11\` 에 있음)을 그 키의 문자열 값 `FilePathCheckerModule` 로 교사가 직접 한 번 등록. 보안 확인을 끄는 설정이라 Claude 는 대신 등록하지 않는다. 등록 여부는 파이썬 `winreg` 로 읽어 확인할 수 있다(`classmanage-semester-grading/scripts/assess_pack.py` `hwp_security_module`).

### 📄 기존 `TROUBLESHOOTING.md` 내용

### 트러블슈팅 및 개발 기록 (Troubleshooting & History)

이 문서는 `util-school-print` 스킬을 개발하며 겪었던 주요 기술적 한계와, 이를 우회(Bypass)하기 위해 찾아낸 해결 과정을 기록합니다. 향후 비슷한 자동화 스크립트를 작성하거나 유지보수할 때 귀중한 단서가 됩니다.

---

#### 1. HWP OLE 인쇄 매수(Copies) 속성 주입 오류

##### 🚨 문제 상황
- 최초 OLE 자동화 스크립트에서 인쇄 매수를 설정하기 위해 `pset.HSet.SetItem("Copies", n)` 또는 `pset.Copies = n`을 시도함.
- `Property '<unknown>.Copies' can not be set.` 오류 발생 및 무조건 1장씩만 인쇄되는 현상 발생.

##### 💡 원인 및 해결 방법
- HWP OLE 내부적으로 `HPrint` 파라미터 규격이 엄격하게 정해져 있음. 
- 복사본(매수)을 지정하는 정확한 키 이름은 `Copies`가 아니라 **`NumCopy`** 였음.
- 올바른 HWP OLE 파라미터 주입 패턴 적용:
  ```python
  act = hwp.CreateAction("Print")
  hset = act.CreateSet()
  act.GetDefault(hset)
  hset.SetItem("NumCopy", copies)  # 매수 지정 성공
  act.Execute(hset)
  ```

---

#### 2. HWP OLE 트레이(용지함) 강제 제어 불가

##### 🚨 문제 상황
- 간지(색지)는 B세트(트레이 2), 안내장 본문은 A세트(트레이 1)에서 번갈아가며 나오게 해야 함.
- HWP OLE 파라미터 중 트레이(용지 공급원)를 제어할 수 있는 속성을 찾으려 했으나 작동하지 않음.
- 위키독스(한글 OLE 공식 규격) 확인 결과: `HPrint`에는 `NumCopy`, `Collate`, `Duplex`, `UsePrinterName`은 존재하나, **용지 공급원(트레이)에 해당하는 `DEVMODE.dmDefaultSource` 제어 속성은 아예 노출되어 있지 않음**을 확인.

---

#### 3. 프린터 트레이 동적 전환과 권한(Access Denied) 문제

이 문제는 스크립트 완성의 가장 큰 난제였습니다. HWP OLE로 트레이를 바꿀 수 없으므로, **"프린터의 시스템 기본 설정을 파이썬으로 잠깐 바꿨다가 윈도우 인쇄를 넘기고 다시 되돌리는"** 전략을 취했습니다.

##### ❌ 실패 1: `PRINTER_INFO_2` 레벨을 통한 시스템 전역 기본값 변경
- `win32print.GetPrinter(h, 2)` 를 호출하여 프린터 전체의 기본 `DEVMODE` 속성을 불러옴.
- 용지함 번호를 `dm.DefaultSource = 3` (트레이2) 으로 변경 후 `win32print.SetPrinter(h, 2, info, 0)` 시도.
- **결과**: `pywintypes.error: (5, 'SetPrinter', '액세스가 거부되었습니다')` 오류 발생.
- **원인**: 레벨 2(`PRINTER_INFO_2`)는 시스템 전역 프린터 속성이므로 **관리자 권한**이 있는 계정이나 프로세스에서만 수정 가능함. 학교 공용 PC의 일반 교사 계정/환경에서는 막힐 수밖에 없음.

##### ✅ 최종 해결: `PRINTER_INFO_9` (사용자 레벨) 우회 적용
- 관리자 권한이 없어도 임시로 인쇄 설정을 바꾸기 위해 `win32print.GetPrinter(h, 9)` 를 사용함.
- **원리**: 레벨 9(`PRINTER_INFO_9`)는 프린터 기기 자체의 세팅이 아니라, **현재 로그인된 사용자의 (Per-User) 프린터 기본 설정**만을 담고 있음. 이를 수정하면 관리자 권한(`Access Denied`) 에러 없이 변경되며, 즉시 그 사용자가 날리는 인쇄 Job에 반영됨.
- **성공적 적용 코드 (`test_print.py` / `batch_print_v2.py`)**:
  ```python
  import win32print
  h = win32print.OpenPrinter(PRINTER_NAME)
  info = win32print.GetPrinter(h, 9)     # Level 9 (User Default) 
  dm = info.get("pDevMode")              # DEVMODE 구조체 접근
  
  orig_tray = dm.DefaultSource           # 원본 기억
  dm.DefaultSource = 3                   # 트레이 2 (고유번호 3) 삽입
  win32print.SetPrinter(h, 9, info, 0)   # 에러 없이 적용 성공!
  # 인쇄 후 orig_tray로 다시 복원 (SetPrinter)
  ```

---

#### 4. 교훈 및 디버깅 팁

1. **하드웨어의 Auto Tray Switching 기능 주의**: 트레이 제어 코드가 완벽해도, 정작 1번 트레이에 백지가 다 떨어지면 복합기는 인쇄를 멈추지 않고 **대체 용지함(동일한 크기가 들어있는 색지함 등)**에서 종이를 마음대로 끌어다 씁니다! 스크립트를 비정상 강제 종료하더라도 이미 스풀된 작업들은 연달아 색지로 나올 수 있으니, 배치 인쇄 전에는 반드시 본문용 용지를 넉넉하게 적재해야 합니다.
2. 드라이버마다 "트레이 2"의 내부 번호가 다릅니다. 후지필름 복합기의 경우 `3`이 트레이 2였으나, 다른 곳에서는 `262` 등의 높은 숫자를 쓸 수 있습니다. **(`list_trays.bat`을 만들어 진단 도구로 평생 활용할 수 있게 된 계기입니다.)**
3. 윈도우 인쇄 제어에서 **"액세스가 거부되었습니다(Error 5)"** 가 뜨면, 프로그램 자체를 무리하게 관리자로 실행하려 하지 말고 사용자 레벨 권한(예: Level 9)으로 제어할 방법이 없는지 API를 우회하는 것이 훨씬 권장됩니다.
4. HWP OLE 자동화는 속성 대입 시 무심코 `.Properties`를 직접 점찍기보단, `SetItem("키이름", 값)` 메서드를 사용하는 것이 안전합니다.

---

#### 5. 일반 문서가 계속 트레이2만 찾는 경우

##### 🚨 문제 상황
- 배치 인쇄 이후 다른 A4 문서를 인쇄하려고 하면, 트레이1에 A4가 있어도 트레이2에 A4가 없다는 이유로 멈춤.
- Windows 프린터 설정 화면에서 용지함을 돌린 것 같아도 계속 트레이2만 사용하려고 함.

##### 💡 원인
- 이 스크립트는 `PRINTER_INFO_9`의 사용자별 기본값(`DEVMODE.DefaultSource`)을 바꿔서 트레이를 전환합니다.
- Windows UI에서 보이는 기본값과 별개로, 현재 로그인 사용자에게만 적용되는 Level 9 값이 남을 수 있습니다.
- 후지필름 `FUJIFILM Apeos C2561 3연구실` 기준 확인된 값:
  - `15` = 자동
  - `1` = 트레이 1
  - `3` = 트레이 2

##### ✅ 복구 방법
1. `reset_printer_tray.bat`을 더블클릭합니다.
2. 출력이 `사용자 기본 용지함(Level 9): 3 -> 15`처럼 나오면 복구된 것입니다.
3. 이후 일반 문서는 자동 용지함(`15`) 기준으로 인쇄됩니다.

##### 재발 방지
- `.env`의 `POST_PRINT_TRAY=15` 설정 때문에 `batch_print_v2.py`는 배치 인쇄 종료 시 사용자별 기본 용지함을 자동으로 `15`로 정리합니다.
- 자동 대신 항상 트레이1로 돌리고 싶으면 `POST_PRINT_TRAY=1`로 바꾸면 됩니다.

##### 그래도 한글의 다른 문서가 계속 트레이2를 찾는 경우
- `ParameterSetObject.pdf`(한컴 공개 참고서, 2026-11-28 저장소에서 빼고 교사 구글 드라이브 `my-skills-개인자료\resource\util-school-print\`로 옮김) 기준 `HPrint`에는 `PrinterPaperSize`, `PrinterPaperWidth`, `PrinterPaperLength`, `PrinterName`은 있지만 트레이/용지함(`DEVMODE.dmDefaultSource`) 파라미터는 없습니다.
- 따라서 Windows 프린터 기본값이 정상인데도 한글에서만 트레이2를 찾으면, 한글이 레지스트리에 저장한 마지막 인쇄 파라미터가 남아 있을 가능성이 큽니다.
- 한글 문서를 모두 저장하고 한글을 완전히 종료한 뒤 `reset_hwp_print_settings.bat`을 실행하세요.
- 이 도구는 `HKCU\Software\HNC\Hwp\*\Parameters\00000215` 값을 JSON으로 백업한 뒤 삭제하고, 프린터 기본 용지함도 `POST_PRINT_TRAY` 값으로 되돌립니다.

<!--
항목 양식 (복사해서 사용)

### ISSUE-001: 한 줄 제목 (YYYY-MM-DD)
- **상태**: 🔵 진행 중 | 📌 백로그 | 🟢 해결 (YYYY-MM-DD)
- **증상**: 무엇이 어떻게 안 됐나 (오류 메시지 그대로)
- **원인**: 확인된 원인
- **해결/조치**: 무엇을 바꿨나, 재발 방지
- **관련 파일**: `script.py`, 커밋 해시
-->
