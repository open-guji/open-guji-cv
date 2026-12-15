import sqlite3,json,numpy as np,sys
from open_guji_cv.clustering.seeding import _unpng
book=sys.argv[1]; db=sys.argv[2]; out=sys.argv[3]
c=sqlite3.connect(db); cur=c.cursor()
ev={r[0] for r in cur.execute('select instance_id from evictions')}
rows=cur.execute("""select g.char,e.instance_id,d.data,a.provenance from exemplars e join glyphs g on g.glyph_id=e.glyph_id
 join derived d on d.instance_id=e.instance_id and d.kind='norm' left join admissions a on a.instance_id=e.instance_id""").fetchall()
X=[];ch=[];ids=[];hum=[]
for char,iid,data,prov in rows:
    if iid in ev or len(char)!=1: continue
    if iid.split(':',1)[0] not in ('v1','v2') : continue   # 只取本书
    X.append(_unpng(data).astype(np.uint8)); ch.append(char); ids.append(iid); hum.append(prov=='human')
np.savez_compressed(out,X=np.stack(X),ch=np.array(ch),ids=np.array(ids),hum=np.array(hum))
print(len(X),len(set(ch)),sum(hum))
