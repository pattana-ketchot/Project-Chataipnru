import json,re,time
from pathlib import Path
import httpx
source=Path('docs/AI_TEST_PROMPTS.md').read_text(encoding='utf-8')
cases=[]
group=''
for line in source.splitlines():
    if line.startswith('## กลุ่ม '): group=line.split('กลุ่ม ')[1].split()[0]
    m=re.match(r'\| `(.+?)` \| (.+?) \|',line)
    if m: cases.append({'group':group,'question':m[1],'expected':m[2]})
# Group H must retain both the assistant reply and the previous question.
cases += [{'group':'H','question':'สาขาวิทยาการคอมพิวเตอร์เรียนกี่หน่วยกิต','expected':'130 หน่วยกิต'}, {'group':'H','question':'แล้วจบไปทำงานอะไรได้บ้าง','expected':'อาชีพวิทยาการคอมพิวเตอร์ โดยไม่ถามสาขาซ้ำ'}]
out=Path('eval/web_prompts_review.json')
records=[]
history=[]
with httpx.Client(timeout=180) as client:
    for i,c in enumerate(cases,1):
        messages=(history if c['group']=='H' else [])+[{'role':'user','content':c['question']}]
        start=time.monotonic()
        try:
            r=client.post('https://stpnru-advisor.duckdns.org/api/chat',json={'messages':messages})
            reply=r.text
            unavailable=r.status_code!=200 or any(w in reply for w in ['ระบบหลักตอบไม่ได้ชั่วคราว','ยังเขียนคำอธิบายประกอบให้ไม่ได้','ระบบตอบไม่ได้ในขณะนี้'])
            row={**c,'http':r.status_code,'reply':reply,'seconds':round(time.monotonic()-start,1),'unavailable':unavailable}
        except httpx.HTTPError as exc:
            row={**c,'reply':'','error':type(exc).__name__,'unavailable':True,'seconds':round(time.monotonic()-start,1)}
        records.append(row)
        out.write_text(json.dumps(records,ensure_ascii=False,indent=2),encoding='utf-8')
        print(f"{i}/{len(cases)} [{c['group']}] {row['seconds']}s unavailable={row['unavailable']} {c['question']}",flush=True)
        if row['unavailable']:
            print('STOP: service unavailable',flush=True)
            break
        if c['group']=='H': history=messages+[{'role':'assistant','content':reply}]
