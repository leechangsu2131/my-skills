# 군영 그림 프롬프트 모음

그림은 ChatGPT·Gemini 같은 그림 AI로 **직접 만든다**. 다른 게임의 그림·화면을 가져오거나 "○○ 게임 스타일"이라고 쓰지 않는다(장르 분위기만).
만든 그림은 아래 이름 그대로 `내 문서\my-skills-data\personal-samguk-camp\art\` 에 넣는다. 다음에 군영을 열 때부터 쓰이고, 없으면 먹그림으로 그린다.

모든 그림에 덧붙일 공통 화풍:
```
hand-painted East Asian ink-wash and watercolor illustration, Three Kingdoms era China,
muted earthy palette with vermilion accents, soft paper texture, cinematic lighting, no text, no logo, no watermark
```

## 서양 사람처럼 나올 때 (2026-12-06)
"armor", "warrior" 처럼 두루뭉술하게 쓰면 그림 AI가 서양 기사를 기본으로 그린다. 군영의 의뢰 창은 아래를 이미 넣어 준다.
1. **시대·복식을 구체적으로**: late Han dynasty, Chinese lamellar armor (zhajia), red-tasseled helmet, ji/guandao, hanfu, black guan hat, jade tablet …
2. **얼굴을 직접**: East Asian (Han Chinese) facial features, black hair tied in a topknot / traditional Chinese updo
3. **빼라고 적기**: Avoid: European or Western facial features, blond or brown hair, medieval European plate armor, fantasy knight look, Japanese samurai armor.
4. **중국어 한 줄**: （东汉末年三国时期的中国人物，东亚面孔，汉服或汉代铠甲） — 시대·얼굴 지시를 더 잘 듣는다
5. **화풍 기준 그림**: 마음에 드는 그림이 하나 나오면 의뢰 창에서 "이 그림을 화풍 기준으로"를 누른다. 그다음부터는 프롬프트 끝에 "첨부한 그림의 화풍에 맞춰"가 붙고, [기준 그림 복사]로 그 그림을 ChatGPT 입력칸에 같이 붙여 넣으면 장수들이 한 게임처럼 같은 화풍으로 나온다.
6. **참고 자료**: 명·청 시대 삼국지연의 목판 삽화(수상 繡像)는 저작권이 끝난 옛 자료라 참고 그림으로 붙여도 된다(위키미디어 공용 등). 다른 게임의 그림을 참고 그림으로 붙이거나 "○○ 게임 화풍"이라고 쓰지 않는다.

## 첫 화면 — `title.png` (가로 1920×1080)
```
Epic landscape at dawn: layered misty mountains fading into fog, a huge red sun behind the peaks,
a lone ancient Chinese fortress on a cliff with banners, pine trees in the foreground, a flock of geese,
wide empty sky in the upper middle for a title, + 공통 화풍
```
가운데 위쪽에 제목 글자가 올라가므로 그 자리는 비워 달라고 한다.

## 군영 땅 — `camp.png` (가로 1200×750, 위에서 비스듬히 내려다본 시점)
건물·장수는 화면이 따로 그리므로 **땅만** 그린다. 화면의 자리와 맞도록 배치를 지켜 달라고 한다.
```
Top-down 3/4 view of an empty ancient Chinese military camp ground, no buildings and no people:
packed earth and grass, a river running along the far right edge (about the right 8% of the image),
dirt roads crossing in an X shape through the center and a road going straight down from the center,
four large flat cleared plots (top-left, top-right, bottom-left, bottom-right) with low wooden fences,
a small open plaza in the middle, scattered pine trees and rocks near the edges, + 공통 화풍
```

## 군영 땅 (밤) — `camp_night.png` (가로 1200×750)
밤(20~7시)에는 이 그림을 쓴다. 없으면 낮 그림을 어둡게 덮는다. 낮 그림과 배치가 같아야 하므로 **낮 그림을 첨부하고** "같은 구도의 달밤으로"라고 하면 잘 맞는다.
```
The same top-down 3/4 view of the empty ancient Chinese military camp ground at night under moonlight, no buildings and no people,
deep blue shadows, (낮 그림과 같은 강·길·네 마당 배치), a few warm torch glows along the roads, + 공통 화풍
```

## 천하 지도 — `world.png` (가로 1200×750)
```
Old hand-drawn map of ancient China on aged paper: mountain ranges drawn as ink peaks, two great rivers
flowing west to east (one in the upper third, one in the lower third), forests as tiny pine symbols,
faded borders, no labels, no city names, + 공통 화풍
```

## 구역 배경 (가로 1536×1024 = 3:2, 사람 없이)
구역(초당·계략실·막사·연무장·나루) 틀 안에 꽉 차게 들어간다. 장수 입간판이 위에 서므로 가운데가 너무 복잡하지 않게.
공통: `background scene, no people, wide 3:2, viewed from slightly above, + 공통 화풍`

| 파일 | 구역 | 프롬프트 앞부분 |
|---|---|---|
| `z_obs.png` | 초당·서고(옵시디언) | a quiet bamboo grove with a scholar's thatched study hut, scroll shelves, ink stones and a small stream |
| `z_inv.png` | 계략실(투자) | an open strategy pavilion with a large map table, an abacus, stacks of ledgers and coins, warm lantern light |
| `z_hq.png` | 중앙 막사(미분류·군주) | the lord's grand command tent with red banners, a raised seat and halberds on racks |
| `z_git.png` | 연무장(깃허브) | a military training ground with weapon racks, straw dummies, a sparring circle and dust in the air |
| `z_web.png` | 나루·수채(홈페이지) | a riverside dock with small wooden warships, sails, ropes and flags over misty water |

## 건물·장소 (정사각 512×512, **배경 투명** PNG, 같은 시점·같은 크기로)
공통: `isometric 3/4 view game building icon, single structure centered, transparent background, + 공통 화풍`

| 파일 | 무엇 | 프롬프트 앞부분 |
|---|---|---|
| `b_armory.png` | 병기창(tools/) | wooden armory with weapon racks of spears and halberds, red lacquered pillars |
| `b_library.png` | 서고(docs/) | scholar's library pavilion with stacked bamboo scrolls, curved tile roof |
| `b_tower.png` | 망루(.github/ 검사) | tall wooden watchtower with a signal drum and a lookout |
| `b_drill.png` | 수련장(tests/) | training yard with straw dummies and an archery target |
| `b_depot.png` | 병참(_shared/) | supply depot with rice sacks, barrels and a cart |
| `p_inn.png` | 객잔(모집) | lively roadside inn with paper lanterns and a wine flag |
| `p_board.png` | 방문 게시판 | wooden notice board covered with paper notices under a small roof |
| `p_desk.png` | 상소함 | lord's writing desk with brush, ink stone and a stack of memorials |
| `p_granary.png` | 병량고 | round granary storehouse with thatched roof |

## 장수 초상화 — `..\portraits\<표시명>.png` (세로 3:4)
군주 모습에도 이 그림이 쓰인다. 인물 묘사는 [plan.md](plan.md) 의 '프롬프트' 절을 따른다.
```
Half-body portrait of <장수 묘사>, + 공통 화풍, vertical 3:4, dark simple background
```

## 지도용 꼬마 그림 — `..\sd\<표시명>.png` (배경 투명, 세로)
```
Cute chibi full-body figure of <장수 묘사>, standing, facing slightly left, transparent background, + 공통 화풍
```
