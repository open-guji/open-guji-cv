"""表格页格窗口 `table_grid`（CV1，2026-12-22；格式见 doc/formats/table_grid.md，缺省不接任何步骤）。

做法：二值化 → 去粗笔画得细线掩膜（thin_mask）→ 剪切占有率峰找竖线（斜率容许，手绘线斜 0.5–1.5°）→ 竖线分带
→ 带内找横线 → 横线连续率 `hrow` 判带是 table／body → 相邻横线与两侧竖线围成斜四边形格（右上原点）。
声明页（`declared`）上没有 table 带时整条带出 `band`（稀疏虚线表）；band 带的虚线行间线按等间距整条检出。
弱线（score<0.7 且贴小字基线）只留 `hl`、标 `weak`，不当格边界（判据见 `_weak_demote`）。

坐标一律右上原点；写死像素按页宽 W／1788（`REF_W`）缩放（Sheldon 12-02）；占有率分箱 `BIN` 取参考页宽下的 40px，
所有册页宽相近（~1788），未随页宽缩放。
入口：`export(gray, declared=False)`，异常或无版框时返回带 `error` 的空结果（`page_suggest:"unknown"`），不抛。
"""
from __future__ import annotations

import cv2
import numpy as np

from . import page_rows as PR

HK=5
PRESS=0.3
ROWF=0.7
CROSS=0.06
HL_OPEN=60
REF_W=1788   # 参考页宽（半页 894）；写死像素都按 W/REF_W 缩放（Sheldon 12-02）

def binar(g):
    lo=np.percentile(g,25); return (g<min(160.0,lo+(float(g.max())-lo)*0.5)).astype(np.uint8)

def thin_mask(ink,k=8):
    thick=cv2.dilate(cv2.erode(ink,np.ones((k,k),np.uint8)),np.ones((k+3,k+3),np.uint8))
    return ink&(1-thick)

SL=np.linspace(-0.025,0.025,34)
BIN=40
def occ_peaks(m,minocc,nms,band=3,mincount=2):
    """沿 axis0 累计的『分箱占有率』峰。m: uint8(0/1)，线沿 axis0 延伸（竖线）。返回 [(pos@yc, slope, occ)]"""
    H,W=m.shape; yc=H/2; mm=cv2.dilate(m,np.ones((1,band),np.uint8)); nb=H//BIN; res=[]
    for s in SL:
        M=np.float32([[1,-s,s*yc],[0,1,0]])
        w=cv2.warpAffine(mm,M,(W,H),flags=cv2.INTER_NEAREST)[:nb*BIN]
        occ=(w.reshape(nb,BIN,W).sum(1)>=mincount).mean(0)
        pk=np.where((occ[1:-1]>=minocc)&(occ[1:-1]>=occ[:-2])&(occ[1:-1]>=occ[2:]))[0]+1
        for x in pk: res.append((float(x),float(s),float(occ[x])))
    out=[]
    for x,s,f in sorted(res,key=lambda r:-r[2]):
        if all(abs(x-o[0])>nms for o in out): out.append((x,s,f))
    return sorted(out)

def frame_rows(ink):
    """版框上下沿：从页缘起第一条连续的粗框带（行墨密度>0.6，允许 ≤3 行空隙）；之后的整行横线（如表头分隔线）不算框。"""
    H,W=ink.shape; d=ink[:,int(.1*W):int(.9*W)].mean(1)
    def scan(rng):
        started=False; end=None; gap=0
        for y in rng:
            if d[y]>0.6: started=True; end=y; gap=0
            elif started:
                gap+=1
                if gap>3: break
        return end
    t=scan(range(int(.1*H))); b=scan(range(H-1,int(.9*H),-1))
    return (t+1 if t is not None else 0)+4,(b if b is not None else H)-4
def frame_cols(ink,ft,fb):
    H,W=ink.shape; d=ink[ft+int(.1*(fb-ft)):fb-int(.1*(fb-ft)),:].mean(0)
    l=0
    for x in range(int(.15*W)):
        if d[x]>0.6: l=x+1
    r=W
    for x in range(W-1,int(.85*W),-1):
        if d[x]>0.6: r=x
    return l+4,r-4
def fill_gaps(thin,V,H,low=0.14,sc=lambda k:k):
    xs=[v[0] for v in V]
    if len(xs)<3: return V
    gaps=np.diff(xs); pitch=float(np.median(gaps[gaps>120])) if (gaps>120).any() else None
    if not pitch: return V
    out=list(V)
    for a,b in zip(V,V[1:]):
        if b[0]-a[0]<1.5*pitch: continue
        lo=int(a[0]+0.6*pitch); hi=int(b[0]-0.6*pitch)
        if hi-lo<10: continue
        pk=occ_peaks(thin[:,lo:hi],low,sc(10))
        cand=sorted(pk,key=lambda r:-r[2])
        for x,s,f in cand:
            xx=x+lo
            if all(abs(xx-o[0])>0.7*pitch for o in out): out.append((xx,s,f))
    return sorted(out)
def grid(g,vocc=0.5,hocc=0.55):
    H,W=g.shape; S=W/REF_W; sc=lambda k:max(1,int(round(k*S))); ink=binar(g); thin=thin_mask(ink)
    ft,fb=frame_rows(ink)
    thv=cv2.morphologyEx(thin_mask(ink,8),cv2.MORPH_OPEN,np.ones((9,1),np.uint8))
    thh=thin_mask(ink,5)|cv2.morphologyEx(thin_mask(ink,8),cv2.MORPH_OPEN,np.ones((1,sc(HL_OPEN)),np.uint8))
    V=occ_peaks(thv[ft:fb],vocc,sc(10)); V=[v for v in V if v[2]>=vocc]
    # 去重：相邻<60px 取占有率高者；去掉贴图边的
    V.sort(); W2=[]
    for v in V:
        if W2 and v[0]-W2[-1][0]<sc(60):
            if v[2]>W2[-1][2]: W2[-1]=v
        else: W2.append(v)
    V=[v for v in W2 if 2<v[0]<W-2]
    V=[v for v in V if v[0]<W-60 or True]
    V=fill_gaps(cv2.morphologyEx(thin_mask(ink,5),cv2.MORPH_OPEN,np.ones((9,1),np.uint8)),V,fb-ft,sc=sc)
    TX=cv2.dilate(cv2.erode(ink,np.ones((9,9),np.uint8)),np.ones((25,25),np.uint8))
    def vfrac(v):
        ys=np.arange(ft,fb,4); xs=np.clip((v[0]+v[1]*(ys-ft-(fb-ft)/2)).astype(int),0,W-1); return float(TX[ys,xs].mean())
    CORE=cv2.erode(ink,np.ones((5,5),np.uint8))
    def pressed(v):
        ys=np.arange(ft,fb,3); xs=np.clip((v[0]+v[1]*(ys-ft-(fb-ft)/2)).astype(int),14,W-15)
        hit=0
        for y,x in zip(ys,xs):
            if CORE[y,x-12:x-5].any() or CORE[y,x+6:x+13].any(): hit+=1
        return hit/len(ys)
    def rowfrac(v):
        ys=np.arange(ft,fb,2); xs=np.clip((v[0]+v[1]*(ys-ft-(fb-ft)/2)).astype(int),2,W-3)
        return float(np.mean([ink[y,x-2:x+3].any() for y,x in zip(ys,xs)]))
    V=[v for v in V if vfrac(v)<0.35 and pressed(v)<PRESS and rowfrac(v)>=ROWF]
    fl,fr=frame_cols(ink,ft,fb); sl=float(np.median([v[1] for v in V])) if V else 0.0
    thv5=cv2.morphologyEx(thin_mask(ink,5),cv2.MORPH_OPEN,np.ones((9,1),np.uint8))
    for fx in (fl,fr):
        if not any(abs(v[0]-fx)<sc(50) for v in V) and 2<fx<W-2:
            # 页缘版心条：版心与表框之间常有一条虚竖线（离页缘 30–140·S px），带边界收到这条线，版心字不进带
            inw=1 if fx<W/2 else -1
            lo,hi=sorted((int(fx+inw*sc(30)),int(fx+inw*sc(140))))
            pk=occ_peaks(thv5[ft:fb,max(0,lo):min(W,hi)],0.25,sc(10)) if hi>lo else []
            pk=[p for p in pk if rowfrac((p[0]+max(0,lo),p[1],p[2]))>=0.5]
            if pk:
                x,sp,f=max(pk,key=lambda r:r[2])
                if not any(abs(v[0]-(x+max(0,lo)))<sc(30) for v in V): V.append((float(x+max(0,lo)),sp,0.0))
            else: V.append((float(fx),sl,0.0))
    V.sort()
    yc=(fb-ft)/2
    vx=lambda v,y: v[0]+v[1]*(y-ft-yc)
    strips=[]
    for a,b in zip(V,V[1:]):
        xa,xb=vx(a,(ft+fb)/2),vx(b,(ft+fb)/2)
        if xb-xa<sc(150 if (a[2]==0.0 or b[2]==0.0) else 70): continue
        x0=int(min(vx(a,ft),vx(a,fb))+8); x1=int(max(vx(b,ft),vx(b,fb))-8)
        if x1-x0<sc(40): continue
        sub=thh[ft:fb,x0:x1]
        hp=occ_peaks(sub.T.copy(),hocc,14,mincount=2) if False else None
        # 横线：转置后同法（线沿 axis0）
        T=sub.T.copy()                      # shape (w,h)；线沿 axis1 → 转置使其沿 axis0？T 的 axis0=x，线(横)沿 x → 沿 axis0 ✓
        pk=occ_peaks(T,hocc,sc(14))
        def hfrac(p):
            xs=np.arange(x0,x1,4); yy=np.clip((p[0]+ft+p[1]*(xs-x0-(x1-x0)/2)).astype(int),0,H-1); return float(TX[yy,xs].mean())
        pk=[p for p in pk if hfrac(p)<0.35]
        def cross(p):
            xs=np.arange(x0,x1,2); yy=np.clip(np.round(p[0]+ft+p[1]*(xs-x0-(x1-x0)/2)).astype(int),10,H-11)
            return float(np.mean([CORE[y-9:y-3,x].any() and CORE[y+4:y+10,x].any() for y,x in zip(yy,xs)]))
        pk=[p for p in pk if p[2]>=0.85 or cross(p)<CROSS]
        ys=[(p[0]+ft,p[1],p[2]) for p in pk]
        strips.append({'x0':x0-8,'x1':x1+8,'ix0':x0,'ix1':x1,'a':a,'b':b,'hl':ys})
    return g,(ft,fb),V,strips
def hrow(ink,s,y,sl):
    """横线沿线连续率：沿线每 2px 取列，线上下 ±2px 内有墨的列占比。真表线 0.8+，字笔画凑出的假线 <0.7。"""
    x0,x1=s['ix0'],s['ix1']; xs=np.arange(x0,x1,2); yy=np.clip(np.round(y+sl*(xs-x0-(x1-x0)/2)).astype(int),3,ink.shape[0]-4)
    return float(np.mean([ink[a-2:a+3,x].any() for a,x in zip(yy,xs)]))
def strip_kinds(strips,ft,fb,ink):
    """每带 table／body。sure＝带宽≥150·S、内部(离版框>120·S px，避开框线)有 ≥2 条 hrow≥0.75 的横线且这类线占内部线数 ≥25%；
    页上有 sure 带时，max hrow≥0.7 的邻带也算 table（虚线表的弱带）；其余 body。S＝页宽/REF_W。10:36 这类正文页全 body。"""
    S=ink.shape[1]/REF_W; m=int(round(120*S)); wmin=150*S; mx=[];sure=[]
    for s in strips:
        hs=[hrow(ink,s,y,sl) for y,sl,f in s['hl'] if ft+m<y<fb-m]
        ns=sum(h>=0.75 for h in hs)
        sure.append((s['ix1']-s['ix0'])>=wmin and ns>=2 and ns>=0.25*len(hs)); mx.append(max(hs) if hs else 0.0)
    anysure=any(sure)
    return ['table' if (sure[i] or (anysure and mx[i]>=0.7 and (strips[i]['ix1']-strips[i]['ix0'])>=wmin)) else 'body' for i in range(len(strips))]

def _segs(flags,step,minlen=12):
    out=[];st=None
    for i,f in enumerate(flags):
        if f and st is None: st=i
        if (not f or i==len(flags)-1) and st is not None:
            en=i if not f else i+1
            if (en-st)*step>=minlen: out.append([st*step,en*step])
            st=None
    # 合并间隙<=12
    m=[]
    for s in out:
        if m and s[0]-m[-1][1]<=12: m[-1][1]=s[1]
        else: m.append(s)
    return m

def band_refine(ink,ft,fb,x0,x1,hl0):
    """band 带的虚线行间分隔线：低阈值剪切占有率峰找淡线，按等间距规整（强峰定周期），缺的按周期补并标 interp。
    少于 5 条强峰（occ≥0.3）或周期不稳时返回原 hl0。返回 [(y@带中心x, 斜率, score, interp)]。"""
    H,W=ink.shape; S=W/REF_W; sc=lambda k:max(1,int(round(k*S)))
    thh=thin_mask(ink,5)|cv2.morphologyEx(thin_mask(ink,8),cv2.MORPH_OPEN,np.ones((1,sc(HL_OPEN)),np.uint8))
    m=np.ascontiguousarray(thh[ft:fb,x0:x1].T)
    pk=[(y+ft,s,f) for y,s,f in occ_peaks(m,0.04,sc(12),band=3,mincount=2)]
    strong=sorted(p for p in pk if p[2]>=0.3)
    # 同一线的剪切别名只留 occ 最大
    st=[]
    for p in sorted(strong,key=lambda p:-p[2]):
        if all(abs(p[0]-q[0])>sc(40) for q in st): st.append(p)
    st.sort()
    if len(st)<5: return hl0
    d=[b[0]-a[0] for a,b in zip(st,st[1:])]; d0=float(np.median(d))
    ks=[max(1,round(x/d0)) for x in d]
    P=float(np.median([x/k for x,k in zip(d,ks) if k==1] or [d0]))
    if sum(1 for x,k in zip(d,ks) if abs(x/k-P)<0.06*P)<0.7*len(d): return hl0
    s0=float(np.median([p[1] for p in st]))
    out=[]; y=st[0][0]
    while y-P>=ft-P/2: y-=P            # 向上退到版框附近
    while y<=fb:
        if y>=ft:
            cand=[p for p in pk if abs(p[0]-y)<=sc(14) and p[2]>=0.08]
            if cand:
                p=max(cand,key=lambda p:p[2]); out.append((p[0],p[1],p[2],False)); y=p[0]
            else: out.append((y,s0,0.0,True))
        y+=P
    return out
WEAK_T=0.7
def _weak_demote(ink,hl,j,W,H,strong=True):
    """假线判据（12-22；弱线部分 CV2 看 89 条标定，强线部分 CV2 看汉书 11:60／新唐书 12 反馈）：
    gap_rel＝线到相邻线最小距离÷本带线距中位数；cross＝沿线每 4px，线上方 5–12px 与下方 6–13px 都有墨的占比（线穿字）。
    - 不看 score：gap_rel<0.1（线挤在一起，大字列里的穿字线）或 cross≥0.2（线整条穿字）→ 降级；
    - score<0.7 的弱线：gap_rel<0.75 或 cross≥0.08 → 降级（真淡线 gap_rel≥0.97、cross≤0.04）。
    降级＝只留 hl 作提示（weak:true）、不当格边界。像素按 W/REF_W 缩放。"""
    S=W/REF_W; ys=[l["a"] for l in hl]; l=hl[j]
    nb=[abs(ys[j]-ys[m]) for m in (j-1,j+1) if 0<=m<len(ys)]
    rowh=float(np.median(np.diff(sorted(ys)))) if len(ys)>2 else 0.0
    gap_rel=(min(nb)/rowh) if (nb and rowh) else 0.0
    xt=np.arange(int(l["xr"][0]),int(l["xr"][1]),max(1,int(round(4*S)))); yy=np.round(l["a"]+l["b"]*(xt-l["xc"])).astype(int); xx=W-1-xt
    a0,a1,b0,b1=[max(1,int(round(v*S))) for v in (5,12,6,13)]; m=a1+2
    ok=(xx>=0)&(xx<W)&(yy>m)&(yy<H-m-b1); yy,xx=yy[ok],xx[ok]
    cross=float(np.mean([ink[y-a1:y-a0,x].any() and ink[y+b0:y+b1,x].any() for y,x in zip(yy,xx)])) if len(yy) else 0.0
    if strong and (gap_rel<0.1 or cross>=0.2):
        return True
    return l["score"]<WEAK_T and (gap_rel<0.75 or cross>=0.08)


XB_COVER=0.45; XB_TOL=5; XB_FRAC=0.6   # 跨带对齐：cover 低于它、又在别的 table 带里找不到 y±XB_TOL·S 的强线对应的，降弱线
def _cross_band_demote(pre,W):
    """列式表（新唐书历志等：竖线列＋稀疏分段线）里的穿字假线（CV2 12-22）：真分段线在各带同一 y 重复出现（cover 0.55–1.0），
    假线 cover≤0.46 且各带 y 互不对齐。只有 ≥2 条 table 带的页才判（单带页没有别带可对，不动）。
    **缺省不开（`export(cross_band=False)`）**：B1 60 页验证，史記年表／汉书侯表各带行线虚线 cover 也低、各带行线常不齐，开了会把真行线成片降掉
    （sj11/189 格 79→24、11/164 79→52 等，16/120 页被改）；各页统计量（每带强线数、跨带共有 y 数）区分不开列式表与史記稀疏带。
    所以只给已标页型的「列式表」用（新唐书历志类），由页型标注点名，不自动识别。"""
    tb=[p for p in pre if p[1]=="table"]
    if len(tb)<2: return
    tol=XB_TOL*W/REF_W
    strong=[[l["a"] for l in p[7] if not l.get("weak") and not l.get("interp") and l["cover"]>=XB_COVER] for p in tb]
    # 页级闸：真分段线要在 ≥60% 的 table 带里同一 y 出现、且这样的 y 有 ≥2 个，才是列式表；汉书／史記表各带行线本来不齐，不动
    ys=sorted(y for L in strong for y in L); cl=[]
    for y in ys:
        if cl and y-cl[-1][-1]<=tol: cl[-1].append(y)
        else: cl.append([y])
    nb=sum(1 for c in cl if sum(1 for L in strong if any(abs(c[0]-y)<=tol*2 for y in L))>=0.6*len(tb))
    if nb<2: return
    allv=[[l["a"] for l in p[7] if not l.get("weak") and not l.get("interp")] for p in tb]
    for i,p in enumerate(tb):
        for l in p[7]:
            if l.get("weak") or l.get("interp") or l["cover"]>=XB_COVER: continue
            hit=sum(1 for k,L in enumerate(allv) if k!=i and any(abs(l["a"]-y)<=tol for y in L))
            if hit<XB_FRAC*(len(tb)-1): l["weak"]=True


def _page_wide(ink,ft,fb,x_ranges=None,like=()):
    """点名的表格页：整页一起定线（`page_rows`）。返回 (V, strips, kinds, hs, grp)，与 `grid()` 同形；一块都没找到返回 None（退回逐栏旧法）。
    V 仍是 (版框中高处 x, 斜率, 占有率)，strips 图左→右；`hs[i]` 是第 i 带的横线 [(带中线处 y, 斜率, 连续率, interp)…]；`grp[i]` 是块号（右→左从 1）或 None。
    `x_ranges`＝半文半表页里表格所在的几段 x 范围（左上原点），范围外的带一律 body。"""
    H,W=ink.shape; S=W/REF_W; sc=lambda k:max(1,int(round(k*S))); yc=(ft+fb)/2
    thv=cv2.morphologyEx(thin_mask(ink,8),cv2.MORPH_OPEN,np.ones((9,1),np.uint8))
    V=PR.page_vlines(ink,ft,fb,occ_peaks(thv[ft:fb],0.12,sc(10)))
    sl=float(np.median([v[1] for v in V])) if V else 0.0
    # 版框两侧、点名范围两侧没线的，补一条伪线（score=0），免得边上的字没有带
    fl,fr=frame_cols(ink,ft,fb)
    sure=[v[0] for v in V if v[2]>=PR.V_RUN]               # 贴着版框的断续线是内框线的残段；外侧还有真线的，那条「版框」是找错的
    near=lambda x,f,none,out:f!=none and abs(x-f)<sc(50) and not out     # 图边没有版框的（订口、版心那侧），离图边近的断续线照样是线
    V=[v for v in V if v[2]>=PR.V_RUN or not near(v[0],fl,4,any(x<fl-sc(50) for x in sure)) and not near(v[0],fr,W-4,any(x>fr+sc(50) for x in sure))]
    real=[v[0] for v in V]
    ends=[x for x,out in ((fl,any(v<fl for v in real)),(fr,any(v>fr for v in real))) if not out]   # 外侧已有真线的，那条「版框」是密排小字凑的
    for x in (*ends,*(x for r in x_ranges or () for x in r)):
        if 2<x<W-2 and not any(abs(v[0]-x)<sc(50) for v in V): V.append((float(x),sl,0.0))
    V.sort()
    if not x_ranges: V=_open_sides(ink,ft,fb,V,sl,sc)
    strips=[]
    for a,b in zip(V,V[1:]):
        if b[0]-a[0]<sc(70): continue
        x0=int(min(a[0]+a[1]*(y-yc) for y in (ft,fb))+8); x1=int(max(b[0]+b[1]*(y-yc) for y in (ft,fb))-8)
        if x1-x0>=sc(40): strips.append({"x0":x0-8,"x1":x1+8,"ix0":x0,"ix1":x1,"a":a,"b":b,"hl":[]})
    inside=[_in_ranges(s,x_ranges) for s in strips]; gs=[]
    for r in (x_ranges or [None]):                         # 隔着正文列的两段表各找各的，不连成一块
        idx=[i for i,s in enumerate(strips) if _in_ranges(s,[r] if r else None)]
        gs+=[[idx[k] for k in g] for g in PR.groups(ink,ft,fb,[(strips[i]["ix0"],strips[i]["ix1"]) for i in idx])]
    alone=not gs and bool(like) and not x_ranges           # 自己一块也没认出来、邻页却是同一张表：整页当一块，照邻页的样子对
    if alone:                                              # 图边补出来的窄条是版心，不算栏
        n=len(strips); core=[i for i,q in enumerate(strips) if q["x1"]-q["x0"]>=sc(130) or not (i==0 and q["a"][2]==0 or i==n-1 and q["b"][2]==0)]
        gs=[core] if core else []
    if not gs: return None
    kinds=["body"]*len(strips); hs=[[] for _ in strips]; grp=[None]*len(strips)
    for n,g in enumerate(reversed(gs),1):
        rows=PR.group_rows(ink,ft,fb,[(strips[i]["ix0"],strips[i]["ix1"]) for i in g],like)
        if alone and len(rows) not in {len(q) for q in like}: continue     # 对不上，照旧不是表
        if not rows: continue                              # 正文里几个「一」凑成的块，整块一量就没有横线了
        for j,i in enumerate(g):
            kinds[i]="table"; grp[i]=n
            hs[i]=[(r["per"][j][0],r["per"][j][1],r["per"][j][2],r["per"][j][3]) for r in rows]
    if "table" not in kinds: return None
    for i in range(1,len(strips)-1):                       # 两侧都是表格带的无线带：整条当一格，字不丢；归右边那块
        if kinds[i]=="body" and inside[i] and kinds[i-1]!="body" and kinds[i+1]=="table": kinds[i]="band"; grp[i]=grp[i+1]
    return V,strips,kinds,hs,grp

def _open_sides(ink,ft,fb,V,sl,sc):
    """订口那一侧常没有版框，表的最后一栏一直画到图边：最外一条竖线以外还有一栏宽、里面一栏的横线近半伸过去的，在图边补一条伪线，那一栏才有格。
    版心也在最外一条竖线以外，那里没有这些横线。"""
    if len(V)<2: return V
    H,W=ink.shape; out=list(V)
    def lines(a,b):                                        # 横贯 [a,b) 一半以上的细线的 y
        on=cv2.dilate(ink[ft+sc(30):fb-sc(30),a:b],np.ones((sc(9),1),np.uint8)).mean(1)>=0.5
        e=np.flatnonzero(np.diff(np.r_[0,on.astype(int),0]))
        return [(u+v)/2 for u,v in zip(e[::2],e[1::2]) if v-u<=sc(24)]
    for x0,x1,n0,n1,edge in ((2,V[0][0]-sc(8),V[0][0]+sc(8),V[1][0]-sc(8),1.0),(V[-1][0]+sc(8),W-2,V[-2][0]+sc(8),V[-1][0]-sc(8),float(W-2))):
        a,b,c,d=map(int,(x0,x1,n0,n1))
        if b-a<sc(70) or d-c<sc(70): continue
        far,near=lines(a,b),lines(c,d)
        if len(near)>=3 and sum(any(abs(y-q)<=sc(12) for q in far) for y in near)>=0.48*len(near): out.append((edge,sl,0.0))
    return sorted(out)

def _in_ranges(s,x_ranges):
    c=(s["ix0"]+s["ix1"])/2
    return not x_ranges or any(lo<=c<=hi for lo,hi in x_ranges)

def _number(strips):
    """给带编号（写进 `tab`、`row`，都从 1）：`tab`＝块，右→左；`row`＝块内第几竖栏（表格行），右→左。`strips` 已是右→左。
    没分过块的（逐栏旧法）：连着的非 body 带算一块。"""
    last=None; tab=0
    for s in strips:
        g=s.pop("grp",None)
        if s["kind"]=="body": last=None; continue
        key=("g",g) if g is not None else ("run",)
        if key!=last: tab+=1; row=0; last=key
        row+=1; s["tab"]=tab; s["row"]=row

def export(g,declared=False,cross_band=False,x_ranges=None,like=()):
    """declared＝本页已由 page_kinds 声明为表：页上没有 table 带时（稀疏虚线表）把每条带整条出 band，字不丢；
    有 table 带的混合页里 body 带仍 body（正文列走原流程）。
    declared 且没点 cross_band 的页，横竖线整页一起定（`_page_wide`，12-27）；一块表都找不到才退回逐栏旧法。
    `x_ranges`＝[(x0,x1)…] 左→右、左上原点，半文半表页（`page_kinds.table_cols`）里表格所在的几段；范围外的带都是 body。
    `like`＝同一张表别的页的横线位置（`page_rows.common_shapes`），本页的线太淡时照它补。"""
    try:
        g,(ft,fb),V,strips=grid(g)
    except Exception as ex:   # 封面页等：无版框/空图，稳妥返回空结果
        return {"v":1,"error":"no_grid:"+type(ex).__name__,"strips":[],"vlines":[],"page_suggest":"unknown","ref_w":REF_W}
    if fb-ft<500 or len(V)<2:
        return {"v":1,"error":"no_grid","strips":[],"vlines":[],"page_suggest":"unknown","ref_w":REF_W}
    H,W=g.shape; ink=binar(g); thin=thin_mask(ink,5)
    wide=_page_wide(ink,ft,fb,x_ranges,like) if declared and not cross_band else None
    if wide: V,strips,kinds_w,hs_w,grp_w=wide
    thick=ink&(1-thin)
    near=cv2.dilate(thin,np.ones((5,5),np.uint8))
    yc=(fb-ft)/2
    def xv(v,y): return v[0]+v[1]*(y-ft-yc)
    TR=lambda x: float(W-1-x)
    out={"v":1,"image_size":[W,H],"frame":[int(ft),int(fb)],"strips":[]}
    nv=len(V)
    for k,(a,b) in enumerate(zip(V,V[1:])):
        pass
    # 竖线 occ/w
    def vline_info(v):
        ys=np.arange(ft,fb,4); xs=np.clip(np.round(xv(v,ys)).astype(int),2,W-3)
        flags=[bool(near[y,x]) for y,x in zip(ys,xs)]
        ws=[]
        for y,x in zip(ys[::6],xs[::6]):
            if ink[y,x]:
                l=x
                while l>0 and ink[y,l-1]: l-=1
                r=x
                while r<W-1 and ink[y,r+1]: r+=1
                ws.append(r-l+1)
        segs=_segs(flags,4)
        return {"a":TR(v[0]+0.0),"b":-float(v[1]),"yc":float(ft+yc),"w":float(np.median(ws)) if ws else None,
                "occ":[[ft+s[0],ft+s[1]] for s in segs],"cover":round(float(np.mean(flags)),3)}
    vi=[vline_info(v) for v in V]
    out["vlines"]=vi
    sidx=0
    kinds=strip_kinds(strips,ft,fb,ink); pre=[]
    # 两侧都是 table 带的无线窄带（表内没横线的大字名列、年表数字列，CV2 12-22）：当 band，整条出一格，不丢字
    kinds=[('band' if (0<i<len(kinds)-1 and k=='body' and kinds[i-1]=='table' and kinds[i+1]=='table') else k) for i,k in enumerate(kinds)]
    if declared and 'table' not in kinds: kinds=['band']*len(kinds)
    if wide: kinds=kinds_w
    elif x_ranges: kinds=[k if _in_ranges(s,x_ranges) else 'body' for k,s in zip(kinds,strips)]
    for si,(st,kd) in enumerate(zip(strips,kinds)):
        # 找该带对应的左右竖线下标
        ia=min(range(nv),key=lambda i:abs(V[i][0]-st['a'][0])); ib=min(range(nv),key=lambda i:abs(V[i][0]-st['b'][0]))
        x0,x1=st['ix0'],st['ix1']; wsub=x1-x0
        hl=[]
        hs_=[(y,s,f,False) for y,s,f in st['hl']]
        if wide: hs_=hs_w[si]
        elif kd=='band': hs_=band_refine(ink,ft,fb,x0,x1,hs_)
        for y,s,f,ip in sorted(hs_):
            xs=np.arange(x0,min(x1,near.shape[1]),4); ys=np.clip(np.round(y+s*(xs-x0-wsub/2)).astype(int),2,H-3)
            flags=[bool(near[yy,xx]) for yy,xx in zip(ys,xs)]
            ws=[]
            for yy,xx in list(zip(ys,xs))[::5]:
                if ink[yy,xx]:
                    u=yy
                    while u>0 and ink[u-1,xx]: u-=1
                    d=yy
                    while d<H-1 and ink[d+1,xx]: d+=1
                    ws.append(d-u+1)
            segs=_segs(flags,4)
            hl.append({"a":float(y),"b":-float(s),"xr":[TR(x1),TR(x0)],"xc":TR(x0+wsub/2),"w":float(np.median(ws)) if ws else None,
                       "occ":[[TR(x0+q[1]),TR(x0+q[0])] for q in segs][::-1],"cover":round(float(np.mean(flags)),3),"score":round(float(f),3),**({"interp":True} if ip else {})})
        # 版框内沿贴着的内框线（离框 <25·S px）不当分格线，免得出薄片空行
        _m=25*W/REF_W; hl=[l for l in hl if ft+_m<l["a"]<fb-_m] if kd!="body" else hl
        # 格
        # 弱线（score<WEAK_T）只作 hl 提示、不当格边界：双行小注行里贴着字基线的假线会把一行小字切成两窗
        if kd=="table" and not wide:
            for jj,l in enumerate(hl):
                if not l.get("interp") and _weak_demote(ink,hl,jj,W,H): l["weak"]=True
        if wide: st["grp"]=grp_w[si]
        pre.append((st,kd,ia,ib,x0,x1,wsub,hl))
    if cross_band: _cross_band_demote(pre,W)
    for st,kd,ia,ib,x0,x1,wsub,hl in pre:
        core=[l for l in hl if not l.get("weak")]
        ylines=[{"y":lambda x,l=l:l["a"]+(-l["b"])*(x-(W-1-l["xc"]))} for l in core]
        hlfull=hl; hl=core
        cells=[]; r=0
        if kd=="body": hl=[]
        # 带上下沿作伪线，使首尾格（线与版框之间）也出窗口；少于 2 条真线的带整条当 band
        if len(hl)<2: ylines=[]
        else:
            ylines=[{"y":(lambda x:ft),"cover":1.0,"score":1.0,"pseudo":True}]+ylines+[{"y":(lambda x:fb),"cover":1.0,"score":1.0,"pseudo":True}]
            hl_=[{"cover":1.0,"score":1.0}]+hl+[{"cover":1.0,"score":1.0}]
        xl=lambda y:xv(V[ia],y); xr=lambda y:xv(V[ib],y)   # 注意 ia/ib 为图左→右，左线 x 小
        if V[ia][0]>V[ib][0]: ia,ib=ib,ia
        if V[ia][0]>V[ib][0]: ia,ib=ib,ia
        if kd=="body": ylines=[]
        elif kd=="band" or not ylines:
            xm=(xv(V[ia],(ft+fb)/2)+xv(V[ib],(ft+fb)/2))/2
            pts=[[round(TR(xv(V[side],y)),1),float(y)] for y,side in [(ft,ib),(ft,ia),(fb,ia),(fb,ib)]]
            cells.append({'kind':'band','r':0,'quad':pts,'ink':-1,'weak':True}); ylines=[]   # band 内的虚横线留在 strip.hl（仅提示 CV2 抹线，不分格）
        for j in range(len(ylines)-1):
            top,bot=ylines[j],ylines[j+1]; xm=(xv(V[ia],(top['y'](x0)+bot['y'](x0))/2)+xv(V[ib],(top['y'](x1)+bot['y'](x1))/2))/2
            pts=[]
            for (ln,side) in [(top,ia),(top,ib),(bot,ib),(bot,ia)]:
                x=xv(V[side],ln['y'](xm))
                for _ in range(2): y=ln['y'](x); x=xv(V[side],y)
                pts.append([round(TR(x),1),round(float(y),1)])
            poly=np.array([[W-1-p[0],p[1]] for p in pts],np.int32)
            bx,by,bw,bh=cv2.boundingRect(poly); bx0,by0=max(0,bx-8),max(0,by-8); at=np.s_[by0:max(by0,by+bh+8),bx0:max(bx0,bx+bw+8)]   # 只看这一格的范围
            msk=np.zeros(thick[at].shape,np.uint8)
            if not msk.size: msk,at=np.zeros((1,1),np.uint8),np.s_[:1,:1]
            else: cv2.fillPoly(msk,[poly-np.array([bx0,by0],np.int32)],1); msk=cv2.erode(msk,np.ones((13,13),np.uint8))
            tx=(thick[at]&msk&(1-near[at])).astype(np.uint8)
            n,_,stt,_=cv2.connectedComponentsWithStats(tx,connectivity=8)
            ink_n=int(sum(1 for i in range(1,n) if stt[i,4]>=40))
            weak=bool(min(hl_[j]['score'],hl_[j+1]['score'])<0.7)
            cells.append({"kind":"cell","r":r,"quad":pts,"ink":ink_n,"weak":weak}); r+=1
        out["strips"].append({"i":sidx,"kind":kd,"ia":ia,"ib":ib,"hl":hlfull if kd!="body" else [],"cells":cells,"grp":st.get("grp")}); sidx+=1
    # 覆盖率：字块（去线后粗笔画连通块）落在哪类带里；带外的整区漏掉能由此发现
    core=cv2.dilate(cv2.erode(ink,np.ones((5,5),np.uint8)),np.ones((15,15),np.uint8))
    n,_,stt,cen=cv2.connectedComponentsWithStats(core,connectivity=8)
    cnt={"table":0,"body":0,"band":0,"out_band":0,"out_frame":0}; outs=[]
    sx=sorted([(min(V[s['ia']][0],V[s['ib']][0]),max(V[s['ia']][0],V[s['ib']][0]),s['kind']) for s in out["strips"]])
    for i in range(1,n):
        if stt[i,4]<400: continue
        cx,cy=cen[i]
        if cy<ft or cy>fb: cnt["out_frame"]+=1; continue
        k=next((kd for a,b,kd in sx if a<=cx<=b),None)
        if k is None: cnt["out_band"]+=1; outs.append([int(stt[i,0]),int(stt[i,1]),int(stt[i,2]),int(stt[i,3])])
        else: cnt[k]+=1
    tot=sum(cnt.values()); out["coverage"]={"blobs":cnt,"out_band_frac":round(cnt["out_band"]/max(1,tot-cnt["out_frame"]),3),"out_band_boxes_tl":outs[:20]}
    # 版心带（贴版边、窄＜0.1W 的 body 带）不参与页型建议：整页是表、只有版心被判 body 的页应建议 table（CV2 12-22）
    _w=lambda s_: abs(V[s_["ia"]][0]-V[s_["ib"]][0])
    _ss=out["strips"]; _edge=[0,len(_ss)-1] if _ss else []
    _body=[s_ for k_,s_ in enumerate(_ss) if s_["kind"]=="body" and not (k_ in _edge and _w(s_)<0.1*W)]
    out["page_suggest"]=("table_cols" if _body else "table") if any(s_["kind"]=="table" for s_ in _ss) else ("band" if any(s_["kind"]=="band" for s_ in _ss) else "body")
    out["ref_w"]=REF_W
    out["strips"].reverse()
    for i,s in enumerate(out["strips"]): s["i"]=i       # 右→左编号（读序）
    _number(out["strips"])
    out["rows_by"]="page" if wide else "strip"
    return out
