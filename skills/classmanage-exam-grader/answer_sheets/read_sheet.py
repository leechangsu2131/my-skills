"""Read marked choice bubbles from a scanned answer sheet using its layout."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import cv2
import fitz
import numpy as np


def load_page(path: Path, dpi: int = 300) -> np.ndarray:
    if path.suffix.lower() == ".pdf":
        doc = fitz.open(path)
        if len(doc) != 1:
            raise ValueError("답안지는 PDF 한 쪽이어야 합니다.")
        pix = doc[0].get_pixmap(matrix=fitz.Matrix(dpi / 72, dpi / 72), alpha=False)
        return cv2.imdecode(np.frombuffer(pix.tobytes("png"), np.uint8), cv2.IMREAD_COLOR)
    img = cv2.imread(str(path), cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError(f"이미지를 열 수 없습니다: {path}")
    return img


def align_page(image: np.ndarray, layout: dict, debug: dict | None = None) -> tuple[np.ndarray, float]:
    """Perspective-align page from the four filled square fiducials."""
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    _, bw = cv2.threshold(gray, 90, 255, cv2.THRESH_BINARY_INV)
    contours, _ = cv2.findContours(bw, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    candidates = []
    for c in contours:
        x, y, w, h = cv2.boundingRect(c)
        if w < image.shape[1] * .012 or h < image.shape[0] * .012:
            continue
        ratio = w / max(h, 1)
        area = cv2.contourArea(c)
        perimeter = cv2.arcLength(c, True)
        approx = cv2.approxPolyDP(c, .035 * perimeter, True)
        solidity = area / max(w*h, 1)
        # Filled corner squares only; bubble rims and filled bubbles are round,
        # and ordinary printed boxes are not close to the page corners.
        margin_x, margin_y = image.shape[1]*.18, image.shape[0]*.18
        near_edge = (x < margin_x or x+w > image.shape[1]-margin_x) and (y < margin_y or y+h > image.shape[0]-margin_y)
        if .72 < ratio < 1.28 and len(approx) == 4 and solidity > .78 and near_edge:
            candidates.append((area, np.array([x + w/2, y + h/2])))
    # Only four corner candidates should remain.
    candidates.sort(key=lambda t: t[0], reverse=True)
    unique=[]
    min_sep=min(image.shape[:2])*.06
    for _,center in candidates:
        if all(np.linalg.norm(center-prior)>min_sep for prior in unique):
            unique.append(center)
    centers = np.array(unique, np.float32)
    h, w = image.shape[:2]
    if len(centers) < 4:
        raise ValueError("네 귀퉁이 검은 표식을 모두 찾지 못했습니다.")
    expected = np.array([[0,0],[w,0],[0,h],[w,h]], np.float32)
    # pick the candidate nearest each image corner, avoiding duplicates
    ordered=[]; available=list(centers)
    for corner in expected:
        ix=min(range(len(available)), key=lambda i: np.linalg.norm(available[i]-corner))
        ordered.append(available.pop(ix))
    src=np.array(ordered,np.float32)
    page=layout["page"]
    mmw, mmh = float(page["width_mm"]), float(page["height_mm"])
    # Mark centers in target correspond to layout marker centers, in mm.
    marks=layout["markers"]
    target=np.array([[ (m['x']+m['w']/2)*w/mmw, (m['y']+m['h']/2)*h/mmh] for m in marks],np.float32)
    if debug is not None:
        debug["markers"] = [{"expected_px": [round(float(x),2), round(float(y),2)],
                             "found_px": [round(float(p[0]),2), round(float(p[1]),2)]}
                            for (x,y),p in zip(target,src)]
    matrix=cv2.getPerspectiveTransform(src,target)
    aligned=cv2.warpPerspective(image,matrix,(w,h),borderValue=(255,255,255))
    # Scale uses full page dimensions and output pixel width.
    return aligned, w/mmw


def crop_mm(image: np.ndarray, rect: dict, px_per_mm: float) -> np.ndarray:
    x,y,w,h=[int(round(float(rect[k])*px_per_mm)) for k in ("x","y","w","h")]
    return image[max(0,y):min(image.shape[0],y+h),max(0,x):min(image.shape[1],x+w)]


def bubble_score(image: np.ndarray, cell: dict, px_per_mm: float) -> float:
    crop=crop_mm(image,cell,px_per_mm)
    if crop.size == 0: return 0.0
    gray=cv2.cvtColor(crop,cv2.COLOR_BGR2GRAY)
    h,w=gray.shape
    # Keep the interior of the circle; omit its printed rim and the small label at top.
    yy,xx=np.ogrid[:h,:w]
    cx,cy=w/2,h/2
    radius=min(w,h)*.34
    mask=((xx-cx)**2+(yy-cy)**2 < radius**2) & (yy > h*.43)
    dark=(gray < 155) & mask
    return float(dark.sum()/max(mask.sum(),1))


def decide(scores: list[float]) -> tuple[int|None,str,str]:
    ranked=sorted(enumerate(scores,1),key=lambda x:x[1],reverse=True)
    best_i,best=ranked[0]
    second=ranked[1][1] if len(ranked)>1 else 0
    if best < .055:
        return None,"확인 필요","표시가 없거나 너무 흐림"
    if second >= .055 and best-second < .035:
        return None,"확인 필요","두 곳 이상 표시가 비슷함"
    return best_i,"ok","가장 진한 한 곳이 기준을 넘음"


def read_sheet(source: Path, layout_path: Path, out_dir: Path, dpi: int=300) -> dict:
    layout=json.loads(layout_path.read_text(encoding="utf-8"))
    original=load_page(source,dpi)
    debug={}
    aligned,ppm=align_page(original,layout,debug)
    out_dir.mkdir(parents=True,exist_ok=True)
    overlay=aligned.copy()
    result={"test_id":layout.get("test_id"),"items":[],"fields":{},"source_name":source.name,"debug":debug}
    for item in layout.get("items",[]):
        if item.get("read_by") != "mark": continue
        scores=[bubble_score(aligned,c,ppm) for c in item.get("cells",[])]
        if scores:
            debug.setdefault("score_ranges",[]).append({"no":item["no"],"scores": [round(s,4) for s in scores]})
        answer,status,why=decide(scores)
        result["items"].append({"no":item["no"],"answer":answer,"status":status,"why":why,"scores":[round(s,4) for s in scores]})
        for c in item.get("cells",[]):
            x,y,w,h=[int(round(float(c[k])*ppm)) for k in ("x","y","w","h")]
            cv2.rectangle(overlay,(x,y),(x+w,y+h),(0,120,255),2)
    for name,rects in layout.get("fields",{}).items():
        crops=[]
        for ix,rect in enumerate(rects,1):
            crop=crop_mm(aligned,rect,ppm)
            filename=f"field_{name}_{ix}.png"
            cv2.imwrite(str(out_dir/filename),crop)
            crops.append({"image":filename,"answer":None,"status":"확인 필요","why":"손글씨 숫자 OCR 미적용"})
            x,y,w,h=[int(round(float(rect[k])*ppm)) for k in ("x","y","w","h")]
            cv2.rectangle(overlay,(x,y),(x+w,y+h),(255,80,0),2)
        result["fields"][name]=crops
    cv2.imwrite(str(out_dir/"overlay.png"),overlay)
    (out_dir/"result.json").write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
    return result


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("scan",type=Path); ap.add_argument("layout",type=Path)
    ap.add_argument("--out",required=True,type=Path); ap.add_argument("--dpi",type=int,default=300)
    args=ap.parse_args(); print(json.dumps(read_sheet(args.scan,args.layout,args.out,args.dpi),ensure_ascii=False,indent=2))

if __name__=="__main__": main()
