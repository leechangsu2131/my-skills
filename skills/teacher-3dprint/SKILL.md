---
name: teacher-3dprint
description: Design classroom-friendly 3D-printable models and deliver usable STL files, including data-based terrain models when real elevation data is required. STL 을 뱀부 스튜디오로 슬라이싱해 프린터 USB 에 넣는 일까지. '이 STL USB 에 넣어줘', '뱀부랩으로 슬라이싱해줘', '185 대화에서 만든 STL 뽑게 해줘', '3D 프린터 출력 파일 만들어줘' 같은 요청에 쓴다.
metadata:
  category: 수업·교사 도구
  status: 개발
  summary: 수업 아이디어·물체·지형을 실제 출력 가능한 STL로 설계한다. 실측 지형, 기능 부품, 식품 몰드 참고 절차와 독도 지형 예제가 있다. STL 을 뱀부 P2S 용으로 슬라이싱해 USB 에 이름 붙여 저장한다.
---

# Teacher 3D Print

Help a teacher turn a lesson idea, object, or real-world feature into a practical 3D-printing deliverable. When the user asks for an STL, the expected result is an actual STL file saved to the workspace, not only modeling advice or code in chat.

## Choose the modeling path

- **Designed object or teaching aid:** Translate the requested use into dimensions, printable parts, and assembly details. Read [references/functional-models.md](references/functional-models.md) when the model has moving, mating, load-bearing, or multi-part features.
- **Food mold or stamp:** Design a positive master for silicone casting when food will touch the finished silicone mold. Read [references/food-mold-masters.md](references/food-mold-masters.md); do not describe an ordinary FDM print as food-safe.
- **Small pressable part (button cap, key):** Read [references/press-buttons.md](references/press-buttons.md) before asking for dimensions.
- **Real terrain or other measured subject:** Use verified source data and preserve its provenance. Read [references/terrain-stl-workflow.md](references/terrain-stl-workflow.md) before acquiring, combining, or meshing geospatial data.
- **Illustrative or invented shape:** A generated shape is acceptable when the user asks for a concept or stylized model. Label it as illustrative; do not present it as a faithful measured object.

When the user supplies or prefers an existing downloadable model, inspect its source, license, dimensions, and mesh integrity before recommending it. Preserve attribution and license terms with any copy saved in the skill folder; check that the slicer preview can repair or print the mesh.

The completed Dokdo terrain example, including its STL, source rasters, preview, and regeneration scripts, is in [examples/dokdo_terrain/README.md](examples/dokdo_terrain/README.md).

## Work toward a printable deliverable

1. Identify the intended learning/use, approximate final size, printer or material constraints, and whether the model should be one piece or assembled. Infer ordinary choices where practical; ask only when an unresolved choice would materially change the model.
2. When the task requires using a website, read the installed `aside-browser` skill and follow its workflow. Run `aside guide` before Aside work; use the Aside CLI (usually `aside exec`) for website tasks, and use `aside repl` only when direct DOM or screenshot inspection is needed (after `aside guide repl`). Use local tools for file processing and mesh generation.
3. Choose a modeling method that suits the geometry and available tools, such as OpenSCAD, Blender, CAD, or a purpose-built mesh script. Keep reusable source files with the output when they help the user revise or regenerate it.
4. Build the actual geometry. For assemblies, design the interfaces together: fit, clearance, retention, motion, orientation, and print orientation must agree across parts.
5. Export STL file(s) in millimeters where the tool supports units. Save them in a clearly named output folder, with a short Korean README describing parts, dimensions, orientation, assembly, and known limits when the set is not self-explanatory.
6. Inspect the exported mesh and its bounding dimensions. Check for degenerate faces, open boundaries, inconsistent normals, unintended intersections, and watertightness where a closed solid is required. Reopen the exported STL in a mesh or slicer tool if one is available; do not claim checks that were not performed.
7. Report the exact output paths, dimensions, what was verified, and any remaining fit or print assumptions. Distinguish a visual/concept model from a tested functional prototype.

## STL → 슬라이싱 → 프린터 USB (`scripts/slice_to_usb.py`)

프린터(P2S)는 PC 와 연결돼 있지 않아 슬라이스한 `.gcode.3mf` 를 USB 로 옮긴다. 뱀부 스튜디오 창은 열지 않는다.

```powershell
# 크롬 185 프로필의 열린 Claude 대화에서 마지막 파일을 받아 USB 까지
python scripts/slice_to_usb.py --chat 185 --name 칸막이_끼움식 --labels "뒤왼쪽판,뒤오른쪽판,앞판,0:끼움시험조각"
# 이미 받은 파일 (선생님은 STL_끌어놓으면_USB로.bat 에 끌어다 놓기)
python scripts/slice_to_usb.py 받은파일.zip --name 칸막이_끼움식
```

1. 대화를 먼저 읽고 **가장 나중에 고친 파일**인지, 그 답이 권한 출력 설정이 무엇인지 확인한다. 기본값과 다르면 옵션(`--infill --density --brim --support --material PETG`)으로 준다.
2. 판마다 무엇이 들었는지 `--labels` 로 붙인다(순서 = ZIP 안 이름순, 여러 파일이면 받은 순). `0:` 처럼 번호를 정할 수 있다 — 먼저 뽑을 시험 조각은 0.
3. 결과: `USB\<이름>_<월일>\<번호>_<설명>_<걸리는 시간>.gcode.3mf`. 있던 파일은 안 덮어쓰고 `_v2`. 같은 것을 `my-skills-data\teacher-3dprint\slices` 에도 남긴다. `--dry-run` 은 USB 에 안 넣음. 다 넣으면 USB 를 안전하게 꺼낸다(쓰는 중이면 안 꺼내고 알림, `--no-eject` 로 끔).
4. `⚠` 줄이 있으면 그대로 넘기지 말고 그림(3mf 안 `Metadata/plate_1.png`)을 보고 정한다.

기본 설정: P2S 0.4 노즐 · 0.20mm Standard · PLA Basic · Textured PEI · 채움 gyroid 15% · Z hop 0.4 Normal · 서포트 끔. 브림은 가늘고 높은 부품(높이가 두께의 5배 넘음)이 있으면 4mm, 판 끝 여유가 0.5mm 안 되면 3 → 2mm.

## 고칠 때
- 뱀부 CLI 는 프로필의 `inherits`·`include` 를 안 따라가 `One of the plate is empty or has no object fully inside it` 로 멈춘다 → 부모까지 펼쳐 넘긴다(→ ISSUE-001).
- CLI 가 만든 3mf 는 `printer_model_id` 가 비고 `first_layer_time` 이 쓰레기 값이다 → `fix_3mf` 가 채운다(→ ISSUE-001).
- 크롬이 '여러 파일 다운로드'를 물으면 [허용]을 누른다(교사 허락 2026-12-24). 다른 권한 창은 누르지 않는다.
- 눌리는 부품이 "안 눌릴 것 같다"면 돌기와 전체 높이를 같이 줄이지 말고 눌림 공간(홈 가장자리 깊이 − 부품 가장자리 밑면 깊이)을 계산해 돌기를 늘린다 → [references/press-buttons.md](references/press-buttons.md) (→ ISSUE-003).

## Boundaries

- Do not stop at a recipe or a code snippet when an STL deliverable was requested and the workspace can produce it.
- Do not imply that separate parts assemble or move correctly just because they were exported. Design and inspect their mating geometry; state any untested tolerances.
- For data-driven models, do not invent, silently interpolate, or mislabel source measurements. If data is unavailable or incompatible, report the limitation and offer a clearly labeled alternative.
- Use public and user-provided materials within their stated terms. Do not bypass access controls or proceed through payment, personal-data submission, or binding terms acceptance on the user's behalf.

