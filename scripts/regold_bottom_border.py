"""殿本下版框金标按口径重配（CV1，2026-11-29）。

口径（CV0 确认，抄 ZM）：金标线 = 内框细线；没有细线时落粗框条上沿的白缝（上沿 −4px），与 `pull_inner_line` 一致。
配准（`migrate_old_gold.py`）后有些页的端点落在粗框条里 5–30px 深处：只改这些端点，其余逐字不动。
端点处取 ±100px 宽的窗、按金标斜率拉平算行墨覆盖；端点在粗条（≥10 行、覆盖 ≥0.6）内才动，
移到条上方 45px 内最靠文字的细线（≤9 行、覆盖 ≥0.30），没有就到条上沿 −4；位移 >50px 的不动。
改过的页带 `regold`（端、落点、位移）。需要 GUJI_WORKSPACE（取原图）。

用法：python scripts/regold_bottom_border.py <旧 frozen_current.jsonl> <新 jsonl>
"""
import json,sys,cv2,numpy as np
from open_guji_cv.core.book import load_book
from open_guji_cv.eval.benches.layout_legacy import INK_THRESHOLD
SRC,DST=sys.argv[1],sys.argv[2]
HW=100;THICK_MIN=10;THIN_MAX=9;THIN_COV=0.30;BAR_COV=0.6;MARGIN=4;MAXMOVE=50
def runs(b):
    out=[];i=0
    while i<len(b):
        if b[i]:
            j=i
            while j<len(b) and b[j]: j+=1
            out.append((i,j));i=j
        else:i+=1
    return out
rows=[json.loads(l) for l in open(SRC)];books={};out=[];ch=0;kinds={'thin':0,'bar':0}
for it in rows:
    b=books.setdefault(it['book'],load_book(it['book']));g=cv2.imread(str(b.raw_path(it['page'])),0)
    m=(g<INK_THRESHOLD).astype(np.float32);H,W=m.shape
    sl=(it['y_right_abs']-it['y_left_abs'])/W
    n=dict(it);n['regold']=[]
    for end,xc,key in (('L',int(W*0.12),'y_left_abs'),('R',int(W*0.88),'y_right_abs')):
        yg=it['y_left_abs']+sl*xc
        lo=int(max(0,yg-90));hi=int(min(H,yg+90))
        a,c=max(0,xc-HW),min(W,xc+HW);prof=np.zeros(hi-lo);cnt=0
        for x in range(a,c,4):
            dy=int(round(sl*(x-xc)));
            if lo+dy<0 or hi+dy>H: continue
            prof+=m[lo+dy:hi+dy,x];cnt+=1
        if not cnt: continue
        prof/=cnt;y0=int(round(yg-lo))
        if not (0<=y0<len(prof)): continue
        bars=[r for r in runs(prof>=BAR_COV) if r[1]-r[0]>=THICK_MIN]
        inbar=[r for r in bars if r[0]-1<=y0<=r[1]+1]
        if not inbar: continue
        top=inbar[0][0]
        thins=[r for r in runs(prof>=THIN_COV) if r[1]-r[0]<=THIN_MAX and top-45<=r[0] and r[1]<=top-2]
        if thins: r=min(thins,key=lambda r:r[0]);t=(r[0]+r[1]-1)/2.0;k='thin'
        else: t=top-MARGIN;k='bar'
        delta=(lo+t)-yg
        if abs(delta)>MAXMOVE: continue
        n[key]=round(it[key]+delta,2);n['regold'].append((end,k,round(delta,1)));kinds[k]+=1
    if n['regold']:ch+=1
    out.append(n)
open(DST,'w').write('\n'.join(json.dumps(x,ensure_ascii=False) for x in out)+'\n')
print('pages changed',ch,'/',len(out),kinds)
