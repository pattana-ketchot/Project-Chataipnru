import json,time
from pathlib import Path
import httpx
rows=[]
history=[]
cases=[('H1','สาขาวิทยาการคอมพิวเตอร์เรียนกี่หน่วยกิต'),('H2','แล้วจบไปทำงานอะไรได้บ้าง'),('unknown','สาขาคอมพิวเตอร์ธุรกิจเรียนกี่หน่วยกิต')]
with httpx.Client(timeout=180) as c:
    for name,q in cases:
        messages=(history if name=='H2' else [])+[{'role':'user','content':q}]
        t=time.monotonic()
        try:
            r=c.post('https://stpnru-advisor.duckdns.org/api/chat',json={'messages':messages})
            row={'case':name,'question':q,'http':r.status_code,'reply':r.text,'seconds':round(time.monotonic()-t,1)}
        except httpx.HTTPError as e:
            row={'case':name,'question':q,'error':type(e).__name__,'reply':'','seconds':round(time.monotonic()-t,1)}
        rows.append(row)
        Path('eval/change_recheck_live.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf-8')
        print(json.dumps(row,ensure_ascii=False),flush=True)
        if name=='H1': history=messages+[{'role':'assistant','content':row['reply']}]
        if row.get('http')!=200 or 'ระบบหลักตอบไม่ได้ชั่วคราว' in row['reply']: break
