import json
import sys
from pathlib import Path

import cv2
import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "answer_sheets"))
from read_sheet import read_sheet


def make_sheet(tmp_path, ppm, rotate):
    layout={"test_id":"fake","page":{"width_mm":210,"height_mm":297},
      "markers":[{"x":7,"y":7,"w":8,"h":8},{"x":195,"y":7,"w":8,"h":8},
                 {"x":7,"y":282,"w":8,"h":8},{"x":195,"y":282,"w":8,"h":8}],
      "fields":{"class":[{"x":30,"y":30,"w":12,"h":12}],"number":[{"x":50,"y":30,"w":12,"h":12},{"x":65,"y":30,"w":12,"h":12}]},
      "items":[]}
    selected=(2,3,None,1,4)  # one-based answer values; fourth mark is a check only
    for i,mark in enumerate(selected,1):
        y=60+i*18
        cells=[{"x":32+j*14,"y":y,"w":9,"h":9,"value":str(j+1)} for j in range(4)]
        layout["items"].append({"no":str(i),"type":"choice","read_by":"mark","cells":cells})
    img=np.full((round(297*ppm),round(210*ppm),3),255,np.uint8)
    for m in layout["markers"]:
        x,y,w,h=[round(m[k]*ppm) for k in ("x","y","w","h")]
        cv2.rectangle(img,(x,y),(x+w,y+h),(0,0,0),-1)
    for i,item in enumerate(layout["items"]):
        mark=selected[i]
        for j,c in enumerate(item["cells"],1):
            x,y,w,h=[round(c[k]*ppm) for k in ("x","y","w","h")]
            cv2.circle(img,(x+w//2,y+h//2),round(w*.47),(0,0,0),max(1,round(ppm*.45)))
            cv2.putText(img,str(j),(x+w//2-round(ppm*.7),y+round(h*.28)),cv2.FONT_HERSHEY_SIMPLEX,max(.25,ppm*.066),(0,0,0),max(1,round(ppm*.25)))
            if mark==j:
                if i==3:
                    cv2.line(img,(x+round(w*.22),y+round(h*.68)),(x+round(w*.43),y+round(h*.86)),(0,0,0),max(2,round(ppm*.5)))
                    cv2.line(img,(x+round(w*.43),y+round(h*.86)),(x+round(w*.78),y+round(h*.52)),(0,0,0),max(2,round(ppm*.5)))
                else:
                    cv2.circle(img,(x+w//2,y+h//2),round(w*.26),(0,0,0),-1)
    if rotate:
        M=cv2.getRotationMatrix2D((img.shape[1]/2,img.shape[0]/2),1.1,1.0)
        img=cv2.warpAffine(img,M,(img.shape[1],img.shape[0]),borderValue=(255,255,255))
    src=tmp_path/"fake.png"; cv2.imwrite(str(src),img)
    lp=tmp_path/"layout.json"; lp.write_text(json.dumps(layout),encoding="utf-8")
    return src,lp


@pytest.mark.parametrize("ppm",[3.78,11.8],ids=["screen-resolution","300dpi"])
@pytest.mark.parametrize("rotate",[False,True],ids=["unaligned","rotated"])
def test_fake_sheet_marks_and_review(tmp_path,ppm,rotate):
    src,lp=make_sheet(tmp_path,ppm,rotate)
    result=read_sheet(src,lp,tmp_path/"out")
    assert [x["answer"] for x in result["items"]]==[2,3,None,1,4]
    assert [x["status"] for x in result["items"]]==["ok","ok","확인 필요","ok","ok"]
    assert (tmp_path/"out"/"overlay.png").exists()
    assert (tmp_path/"out"/"field_number_2.png").exists()
    assert len(result["debug"]["markers"])==4
    for marker in result["debug"]["markers"]:
        assert np.linalg.norm(np.array(marker["expected_px"])-marker["found_px"]) < ppm*5
