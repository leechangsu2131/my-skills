"""갤럭시 노트9 빅스비·전원 버튼 시험판 STL (실물 출력 확인 전). 실행: python make_stl.py"""
import struct, math, collections, pathlib
# 홈 실측(mm): 길이 9.7, 폭 1.2, 가장자리 깊이 3.1, 가운데 깊이 3.7(폭 0.5), 돌출 0.4
L,T     = 9.3, 0.9   # 버튼 길이·폭 (홈보다 한쪽 0.2 / 0.15 작게)
TIP, OUT = 3.7, 0.4  # 돌기 끝이 닿는 깊이, 폰 옆면 위로 나오는 높이
S       = 1.0        # 돌기 길이 → 가장자리 밑면 깊이 2.7, 바닥 3.1 까지 눌림 공간 0.4
NUB     = 0.4        # 돌기 지름 (홈의 깊은 곳 0.5 보다 작게)
H       = TIP+OUT    # 전체 높이
R=T/2; K=H-S
def arc(cx,a0): return [(cx+R*math.cos(math.radians(a0+i*7.5)), R+R*math.sin(math.radians(a0+i*7.5))) for i in range(25)]
outline=arc(L-R,-90)+arc(R,90)   # 위에서 본 알약 모양
def solid(ox,oy):
    F=[]
    v=lambda p,z:(p[0]+ox,p[1]+oy,z)
    def fan(poly,z,up):   # 볼록 다각형
        for i in range(1,len(poly)-1):
            t=(v(poly[0],z),v(poly[i],z),v(poly[i+1],z))
            F.append(t if up else (t[0],t[2],t[1]))
    def wall(p,q,z0,z1):
        F.extend([(v(p,z0),v(q,z0),v(q,z1)),(v(p,z0),v(q,z1),v(p,z1))])
    fan(outline,0,False)              # 바닥(버튼 바깥면)
    n=len(outline)
    for i in range(n): wall(outline[i],outline[(i+1)%n],0,K)
    cx,cy,r,N=L/2,R,NUB/2,48
    ring=lambda rr:[(cx+rr*math.cos(2*math.pi*i/N),cy+rr*math.sin(2*math.pi*i/N)) for i in range(N)]
    base=ring(r)
    ang=lambda p:math.atan2(p[1]-cy,p[0]-cx)%(2*math.pi)
    O=sorted(outline,key=ang); I=base; m=len(O)
    oa=[ang(p) for p in O]+[ang(O[0])+2*math.pi]
    ia=[2*math.pi*k/N for k in range(N+1)]
    # 바깥 윤곽과 돌기 원 사이의 면
    cur=min(range(N),key=lambda k:abs(ia[k]-oa[0])); start=cur
    ic=lambda k:2*math.pi*k/N
    oi=0; ik=start
    while oi<m or ik<start+N:
        if ik>=start+N or (oi<m and oa[oi+1]<=ic(ik+1)):
            F.append((v(I[ik%N],K),v(O[oi%m],K),v(O[(oi+1)%m],K))); oi+=1
        else:
            F.append((v(I[ik%N],K),v(O[oi%m],K),v(I[(ik+1)%N],K))); ik+=1
    zc=H-r                      # 둥근 끝이 시작되는 높이
    rings=[(base,K)]+[(ring(r*math.cos(math.radians(d))),zc+r*math.sin(math.radians(d))) for d in range(0,90,15)]
    for (p,z0),(q,z1) in zip(rings,rings[1:]):
        for k in range(N):
            n2=(k+1)%N
            F.extend([(v(p[k],z0),v(p[n2],z0),v(q[n2],z1)),(v(p[k],z0),v(q[n2],z1),v(q[k],z1))])
    last,z=rings[-1]
    for k in range(N): F.append((v(last[k],z),v(last[(k+1)%N],z),v((cx,cy),H)))
    E=collections.Counter()
    key=lambda p:tuple(round(c,5) for c in p)
    for f in F:
        for i in range(3): E[(key(f[i]),key(f[(i+1)%3]))]+=1
    bad=[e for e,c in E.items() if c!=1 or E[(e[1],e[0])]!=1]
    assert not bad, bad[:4]
    return F
F=solid(0,0)+solid(14,0)
with open(pathlib.Path(__file__).with_name("note9_buttons.stl"),"wb") as f:
    f.write(b"\0"*80+struct.pack("<I",len(F)))
    for t in F: f.write(struct.pack("<12fH",0,0,0,*t[0],*t[1],*t[2],0))
P=[x for t in F for x in t]
print(len(F),[(round(min(q[i] for q in P),2),round(max(q[i] for q in P),2)) for i in range(3)])
