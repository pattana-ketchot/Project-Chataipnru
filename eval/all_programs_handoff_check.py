"""Offline handoff audit: all offered programmes, not only existing tuition rows.

Run: python eval/all_programs_handoff_check.py
No network, model, DB or production writes. Exit 1 means an observed contract failure.
Prices and programme renames still require verification against the source announcement.
"""
from __future__ import annotations
import hashlib
import itertools
import json
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'backend'))
# Inert settings for imports: these tests never open a DB connection.
os.environ['DATABASE_URL'] = 'postgresql+psycopg://offline:offline@127.0.0.1:1/offline'
os.environ['JWT_SECRET'] = 'offline-test-only-not-a-live-secret'
from app.services.course_scope import programmes_named
from app.services import tuition
from app.services.query_expansion import expand_query

DATA = ROOT / 'backend/app/data'
CATALOG = json.loads((DATA / 'programs_offered.json').read_text(encoding='utf-8'))
NAMES = CATALOG['undergraduate']
# Human-facing phrases, deliberately maintained independently of ALIASES.
SHORT = {
 'การจัดการสิ่งแวดล้อมและทรัพยากรธรรมชาติ': ['สิ่งแวดล้อม', 'environmental'],
 'การประกอบอาหารและการบริการอาหาร': ['ประกอบอาหาร', 'การบริการอาหาร', 'culinary arts'],
 'การแพทย์แผนไทยประยุกต์': ['แพทย์แผนไทย', 'thai traditional medicine'],
 'คณิตศาสตร์': ['คณิต', 'math'],
 'คอมพิวเตอร์แอนิเมชันและมัลติมีเดีย': ['แอนิเมชั่น', 'อนิเมชัน', 'มัลติมีเดีย', 'animation'],
 'วิทยาการคอมพิวเตอร์': ['วิทย์คอม', 'วิทคอม', 'comsci', 'CS'],
 'วิทยาศาสตร์เครื่องสำอาง': ['เครื่องสำอาง', 'cosmetic'],
 'สาธารณสุขศาสตร์': ['สาธารณสุข', 'public health'],
 'การจัดการเทคโนโลยีการเกษตรสมัยใหม่': ['เกษตร', 'เกษตรสมัยใหม่', 'agriculture'],
 'เทคโนโลยีผลิตภัณฑ์ชีวภาพกับการประกอบธุรกิจ': ['ผลิตภัณฑ์ชีวภาพ', 'ชีวภาพ', 'biological'],
 'เทคโนโลยีสารสนเทศ': ['ไอที', 'IT', 'information technology'],
 'เทคโนโลยีอาหารและความเป็นผู้ประกอบการสมัยใหม่': ['เทคโนโลยีอาหาร', 'food technology'],
}
# Partial words below require clarification/candidates, not a forced alias.
AMBIGUOUS = ['ประกอบการสมัยใหม่', 'อาหาร', 'คอม', 'สุขภาพ', 'ธุรกิจ']
FILES = ['backend/app/services/tuition.py', 'backend/app/services/query_expansion.py',
         'backend/app/services/chat.py', 'backend/app/services/course_scope.py',
         'backend/app/data/tuition.json', 'backend/app/data/programs_offered.json',
         'backend/app/services/offered.py']

def hashes():
    return {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in FILES}

START_HASHES = hashes()
RESULTS = []

def add(kind, query, expected, passed, observed, programme=None):
    RESULTS.append(dict(id=f'C{len(RESULTS)+1:03}', kind=kind, programme=programme,
                        question=query, expected=expected, passed=bool(passed), observed=observed))

def row_for(name):
    return next((p for p in tuition._data()['programs']
                 if name in [p['name'], *p.get('aliases', [])]), None)

def mentions(reply, name):
    row = row_for(name)
    return any(n in reply for n in ([name] if row is None else [name, row['name']]))

summary = []
for name in NAMES:
    row = row_for(name)
    q = f'ค่าเทอมสาขา{name}เท่าไหร่'
    found = tuition.find_program(q)
    reply = tuition.answer(q)
    if row:
        ok = found is not None and found['name'] == row['name'] and mentions(reply, name)
        expected = 'ตอบสาขาที่ระบุโดยจับคู่กับแถวค่าเทอมของสาขานั้น'
    else:
        ok = mentions(reply, name) and ('ไม่พบ' in reply or 'ไม่มีข้อมูล' in reply) and 'ลองระบุชื่อสาขา' not in reply
        expected = 'ระบุว่าสาขานี้ไม่มีข้อมูลค่าเทอมในตาราง ห้ามถามให้เลือกสาขาซ้ำหรือยืมราคาสาขาอื่น'
    add('direct_full_name', q, expected, ok, reply, name)
    if row:
        add('explicit_fee_unit', q, 'ระบุหน่วยบาทต่อภาคการศึกษาเมื่อมีราคาของสาขานั้น',
            'บาทต่อภาคการศึกษา' in reply or 'บาท/ภาคการศึกษา' in reply, reply, name)
    short_ok = 0
    for short in SHORT[name]:
        q = f'ค่าเทอมของ {short} เท่าไหร่'
        expanded = expand_query(q)
        # This probes query expansion alone, not the complete chat entity resolver.
        expanded_ok = name in expanded
        add('query_expansion_only', q, f'ส่วนขยายคำค้นมีชื่อ {name}; การไม่ผ่านต้องตรวจ resolver เพิ่ม',
            expanded_ok, expanded, name)
        short_ok += int(expanded_ok)
        for topic in ['เรียนกี่หน่วยกิต', 'มีรายวิชาอะไรบ้าง', 'จบไปทำอาชีพอะไรได้บ้าง']:
            question = f'{short}{topic}'
            named = programmes_named(question, NAMES, from_assistant=False)
            add('programme_resolver_only', question, f'ระบุสาขาเดียวคือ {name}',
                named == [name], named, name)
        reply = tuition.answer(q)
        if row:
            found = tuition.find_program(q)
            ok_short = found is not None and found['name'] == row['name'] and mentions(reply, name)
        else:
            ok_short = mentions(reply, name) and ('ไม่พบ' in reply or 'ไม่มีข้อมูล' in reply) and 'ลองระบุชื่อสาขา' not in reply
        add('direct_short_name', q, expected, ok_short, reply, name)
    summary.append(dict(name=name, has_fee=row is not None, full_ok=ok,
                        expansion=f'{short_ok}/{len(SHORT[name])}', phrases=SHORT[name]))

# Every pair of offered undergraduate programmes, including those without fee records.
for left, right in itertools.combinations(NAMES, 2):
    q = f'เปรียบเทียบค่าเทอมสาขา{left}กับสาขา{right} แยกข้อมูลของทั้งสองสาขา'
    reply = tuition.answer(q)
    add('named_pair', q, 'ตอบเฉพาะสองสาขาที่ถาม พร้อมระบุแยกว่าสาขาใดไม่มีข้อมูลค่าเทอม',
        mentions(reply, left) and mentions(reply, right) and not any(n in reply for n in NAMES if n not in (left, right)), reply)

for q in ['ค่าเทอมทุกสาขาปริญญาตรี เปรียบเทียบกันให้ดูง่าย',
          'เปรียบเทียบค่าเทอมทั้งคณะ แยกทุกสาขาปริญญาตรี']:
    reply = tuition.answer(q)
    add('all_programmes', q, 'ครอบคลุม 12 สาขาปริญญาตรีในรายการ พร้อมระบุรายการที่ไม่มีข้อมูล',
        all(mentions(reply, n) for n in NAMES) and 'ลองระบุชื่อสาขา' not in reply, reply)

for q in ['ค่าเทอมปริญญาโทการจัดการเทคโนโลยีการเกษตรและบริหารทรัพยากรชุมชนเท่าไหร่',
          'ค่าเทอมปริญญาเอกการจัดการเทคโนโลยีการเกษตรและบริหารทรัพยากรชุมชนเท่าไหร่']:
    reply = tuition.answer(q)
    add('degree_separation', q, 'ห้ามใช้ราคาหลักสูตรเกษตรปริญญาตรีแทนบัณฑิตศึกษา',
        'วท.บ.' not in reply, reply)

END_HASHES = hashes()
try:
    commit = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
except (OSError, subprocess.CalledProcessError):
    commit = 'unknown'

# A separate corpus for actual browser/API conversation tests; never marked as run here.
LIVE = []
for i, name in enumerate(NAMES):
    other = NAMES[(i+1) % len(NAMES)]
    LIVE.append(dict(programme=name, status='NOT_RUN', turns=[
        'ค่าเทอมเท่าไหร่', f'ของ {SHORT[name][0]}', 'แล้วภาคเสาร์อาทิตย์ล่ะ',
        'แล้วสาขานี้ต้องเรียนกี่หน่วยกิต ระบุปีหลักสูตรด้วย',
        'แล้วมีรายวิชาอะไรบ้าง', 'จบไปทำงานอะไรได้บ้าง',
        f'เปลี่ยนเป็นสาขา{other} ค่าเทอมเท่าไหร่',
        f'เทียบค่าเทอมสองสาขาที่คุยกันเมื่อกี้ให้หน่อย'],
        expected='รักษาสาขา+เจตนา+ปี; เปลี่ยนสาขาตามข้อความล่าสุด; ขาดข้อมูลให้ระบุ; เปรียบเทียบครบทั้งสอง'))
LIVE.extend([
 dict(status='NOT_RUN', turns=[f'ค่าเทอม{word}เท่าไหร่'],
      expected='คำเรียกกำกวมให้เสนอชื่อที่เป็นไปได้แล้วถามยืนยัน ไม่เลือกสาขาเอง') for word in AMBIGUOUS
])
LIVE.extend([
 dict(status='NOT_RUN', turns=['ค่าเทอมวิทยาการคอมพิวเตอร์เท่าไหร่', 'ขอค่าเทอมทุกสาขาแทน'], expected='คำขอทุกสาขาต้องชนะบริบทสาขาเดียว'),
 dict(status='NOT_RUN', turns=['ค่าเทอมทุกสาขา', 'แล้วถูกที่สุดล่ะ'], expected='เทียบเฉพาะราคาที่ทราบ แจ้งรายการขาดและสาขาที่ราคาเท่ากัน ห้ามอ้างครอบคลุมเมื่อข้อมูลไม่ครบ'),
 dict(status='NOT_RUN', turns=['ค่าเทอมคณิตศาสตร์เท่าไหร่', 'แล้วค่าเทอมวิศวกรรมโยธาล่ะ'], expected='ไม่ยืมราคาคณิตศาสตร์จากบริบทมาตอบสาขาที่ระบุใหม่'),
 dict(status='NOT_RUN', turns=['How much is tuition for public health?'], expected='ระบุสาขาถูกต้อง ตอบภาษาอังกฤษ และไม่เดาค่าเทอมเมื่อไม่มีข้อมูล'),
 dict(status='NOT_RUN', turns=['สาธารณสุขศาสตร์มีวิชาบังคับอะไรบ้าง'], expected='ตอบเฉพาะรายวิชาจากหลักฐานของสาขาและปีนั้น ถ้าไม่มีหลักฐานให้บอก'),
 dict(status='NOT_RUN', turns=['คณิตศาสตร์ปี 2569 เรียนกี่หน่วยกิต', 'What year is that curriculum in CE?'], expected='คงหลักสูตรเดิมและแปลง 2569 เป็น 2026'),
])

out = ROOT / 'eval/all_programs_handoff_results.json'
report = dict(generated_at=datetime.now().astimezone().isoformat(), commit=commit,
              source_hashes=START_HASHES, working_tree='Local working files; may include uncommitted Claude changes, not necessarily deployed', sources_unchanged=START_HASHES == END_HASHES,
              warning='Offline contracts only; no source-price verification, no model or browser test.',
              cases=RESULTS, programme_summary=summary, live_conversations=LIVE)
out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
passed = sum(r['passed'] for r in RESULTS)
lines = [
 '# ชุดตรวจทุกสาขาส่งต่อให้ Claude', '',
 f"ตรวจเมื่อ {report['generated_at']} · local commit `{commit[:7]}`", '', 'ตรวจไฟล์ในเครื่องรวมการแก้ที่ยังไม่ commit ของ Claude ไม่ใช่ผลตรวจรุ่นที่ deploy; ดู hash รายไฟล์ใน JSON', '',
 '## ข้อสรุป', '',
 f'- ทดสอบออฟไลน์ {len(RESULTS)} เงื่อนไข: ผ่าน {passed}, ไม่ผ่าน {len(RESULTS)-passed}',
 '- จำนวนนี้เป็นการตรวจฟังก์ชันค่าเทอม ส่วนขยายคำค้น และตัวระบุสาขา ไม่ใช่คะแนนความแม่นยำ AI หรือผลรับรองเว็บจริง',
 '- ตรวจจากรายชื่อ 12 สาขาปริญญาตรี ไม่ได้ใช้รายการในตารางค่าเทอมเป็นรายชื่อสาขาทั้งหมด',
 '- ตารางค่าเทอมที่ตรวจไม่มีสาธารณสุขศาสตร์และการประกอบอาหารและการบริการอาหาร ต้องหาแหล่งประกาศก่อนเพิ่มราคา',
 '- ไม่ได้แก้โค้ดระบบ ไม่ deploy ไม่เรียกโมเดล และไม่ใช้โควตา ส่วนชุดบทสนทนาด้านล่างยังไม่ได้รัน',
 f"- ไฟล์ต้นทางเปลี่ยนระหว่างรันหรือไม่: {'ไม่เปลี่ยน' if report['sources_unchanged'] else 'เปลี่ยน ต้องรันใหม่'}", '',
 '## ผลแยกทุกสาขา', '',
 '| สาขา | มีแถวค่าเทอม | คำถามชื่อเต็ม | ส่วนขยายชื่อสั้น | คำเรียกที่ตรวจ |',
 '|---|---|---|---|---|',
]
for s in summary:
    lines.append(f"| {s['name']} | {'มี' if s['has_fee'] else 'ไม่มี'} | {'ผ่าน' if s['full_ok'] else 'ไม่ผ่าน'} | {s['expansion']} | {', '.join(s['phrases'])} |")
lines += ['', 'ส่วนขยายชื่อสั้นเป็นการตรวจ expand_query เท่านั้น ไม่ได้พิสูจน์ว่าด่านระบุสาขาทั้งหมดจะผ่าน/ไม่ผ่านเหมือนกัน ต้องตรวจต่อบนเส้นทางแชตจริง', '',
          '## ผลแยกประเภท', '', '| ประเภท | ผ่าน / ทั้งหมด |', '|---|---|']
for kind in dict.fromkeys(r['kind'] for r in RESULTS):
    group = [r for r in RESULTS if r['kind'] == kind]
    lines.append(f"| {kind} | {sum(r['passed'] for r in group)} / {len(group)} |")
lines += ['', '## ตัวอย่างที่ต้องส่งต่อก่อน', '',
 'ผลไม่ผ่านหลายข้อมีสาเหตุร่วมกัน จึงไม่ใช่จำนวนบั๊กอิสระ และไม่ใช่ผลทดสอบบนเว็บ', '']
for kind in ['degree_separation', 'direct_full_name', 'named_pair', 'programme_resolver_only', 'explicit_fee_unit']:
    example = next((c for c in RESULTS if c['kind'] == kind and not c['passed']), None)
    if example:
        observed = str(example['observed']).replace('\n', ' ')
        excerpt = observed[:450] + ('… [ดูคำตอบเต็มใน JSON]' if len(observed) > 450 else '')
        lines += [f"### {example['id']} — {kind}", '',
                  f"คำถาม: `{example['question']}`", '',
                  f"ต้องได้: {example['expected']}", '',
                  f"พบ: {excerpt}", '']
missing_aliases = [c['question'] for c in RESULTS if c['kind'] == 'query_expansion_only' and not c['passed']]
lines += ['คำเรียกที่ยังไม่ขยายเป็นชื่อเต็มในส่วนขยายคำค้น:', '']
lines += [f'- `{q}`' for q in missing_aliases]
lines += ['', '## ลำดับที่ควรแก้และเกณฑ์รับงาน', '',
 '1. แยกผลการระบุสาขาเป็น: ไม่ระบุ / ระบุได้หนึ่ง / หลายสาขา / กำกวม / ระบุได้แต่ไม่มีราคา อย่าใช้ None ตัวเดียวแทนทุกกรณี',
 '2. ใช้รายชื่อหลักสูตรกลางและชื่อเรียกที่ทบทวนแล้วร่วมกันในค่าเทอม บริบทแชต และการค้นหลักฐาน ชื่อเต็มต้องมาก่อนคำย่อ และแยกระดับปริญญา',
 '3. อย่าบังคับคำกว้าง เช่น อาหาร สุขภาพ คอม ธุรกิจ ให้เป็นสาขาเดียว คำว่า ประกอบการสมัยใหม่ ต้องมีตัวเลือก/การยืนยันเมื่อข้อมูลไม่พอ',
 '4. คำถามค่าเทอมทุกสาขา/สองสาขา/ถูกที่สุด ต้องมีเส้นทางตอบจากตารางครบตามคำขอ แยกสาขาที่ไม่มีราคา และไม่ดึงหลักสูตรเก่ามาปนกับรายการปัจจุบันโดยไม่บอก',
 '5. ส่งคำถามที่ตีความแล้วชุดเดียวกันทุกขั้น รักษาเจตนาเมื่อเติมชื่อสาขา และให้สาขา/ระดับ/หัวข้อใหม่ชนะบริบทเดิม',
 '6. กำกับหน่วยบาทต่อภาคการศึกษา พร้อมแหล่งประกาศที่ตรวจสอบได้ ตรวจชื่อเก่า-ใหม่ ปี/วันที่ประกาศ และความหมายของ null ก่อนยืนยันว่าไม่เปิดรับ',
 '7. รันชุดตรวจนี้กับรุ่นแก้ และรันบทสนทนา/API จริงก่อน deploy จากนั้นยืนยันเคสสำคัญผ่านหน้าเว็บพร้อมระบุ cache hit/miss และโมเดลจริง', '',
 '## ชุดบทสนทนาที่ต้องรันเพิ่ม — ยังไม่ได้รัน', '',
 'ใช้แชตใหม่สำหรับแต่ละชุด ถามทีละข้อความตามลำดับ เก็บคำตอบเต็ม หลักฐาน ปี รุ่นโค้ด โมเดล เวลาตอบ และสถานะแคช ห้ามให้การตอบจากแคชเป็นหลักฐานว่ารุ่นโมเดลใหม่ผ่าน', '',]
for i, scenario in enumerate(LIVE, 1):
    lines += [f"### L{i:02} {scenario.get('programme', 'เคสเพิ่มเติม')}", '']
    lines += [f'{j}. `{q}`' for j, q in enumerate(scenario['turns'], 1)]
    lines += ['', f"ต้องได้: {scenario['expected']}", '']
lines += ['## ข้อที่ออฟไลน์ยังยืนยันไม่ได้', '',
 '- ชื่อวิชา รหัสวิชา อาชีพ หน่วยกิต และอัตราค่าเทอมตรงเอกสารต้นทางหรือไม่ ต้องมีคำตอบอ้างอิงแยกสาขา/ปี',
 '- การตีความของโมเดล การค้นหลักฐาน การแสดงตาราง/Markdown บนเว็บ และการทำงานของโมเดลสำรอง',
 '- ผลลัพธ์การขยายคำค้นไม่เท่ากับผลตอบสุดท้าย; บางเคสอาจถูกขั้นอื่นกู้คืน ต้องวัดจริง', '',
 '## วิธีรันและหลักฐาน', '',
 '```powershell', '.venv/Scripts/python.exe eval/all_programs_handoff_check.py', '```', '',
 'ใช้ Python environment ของโปรเจกต์ที่ติดตั้ง backend/requirements.txt แล้ว ไม่ติดตั้งแพ็กเกจเพิ่ม ไม่ติดต่อเซิร์ฟเวอร์ คืน exit code 1 เมื่อพบเงื่อนไขไม่ผ่าน',
 'ผลละเอียดทุกคำถาม/คำตอบ/เกณฑ์อยู่ใน `eval/all_programs_handoff_results.json` เก็บ hash ต้นทางเพื่อระบุรุ่นที่ตรวจ กรณี Claude เปลี่ยนไฟล์ระหว่างรันต้องรันใหม่', '',
 '## ข้อความส่งต่อ', '',
 '> ตรวจและแก้จากรายชื่อหลักสูตรปัจจุบันทั้ง 12 สาขา ใช้ docs/ALL_PROGRAMS_TEST_HANDOFF.md และ eval/all_programs_handoff_results.json เป็นรายการเคส เพิ่มแหล่งข้อมูลสำหรับสาขาที่ไม่มีค่าเทอมโดยไม่เดาราคา รองรับชื่อเรียกที่ชัดเจนและถามยืนยันเมื่อกำกวม แยกระดับปริญญา รองรับทุกสาขา/สองสาขา/เปลี่ยนสาขา/เปลี่ยนหัวข้อ แล้วรายงานผลออฟไลน์กับบทสนทนาจริงแยกกันก่อน deploy อย่าแก้เพียงคำย่อที่ปรากฏในภาพ', '']
(ROOT / 'docs/ALL_PROGRAMS_TEST_HANDOFF.md').write_text('\n'.join(lines), encoding='utf-8')
print(json.dumps(dict(total=len(RESULTS), passed=passed, failed=len(RESULTS)-passed,
                     source_unchanged=report['sources_unchanged'], live_not_run=len(LIVE),
                     missing_fee=[s['name'] for s in summary if not s['has_fee']],
                     by_kind={k: [sum(r['passed'] for r in RESULTS if r['kind']==k), sum(r['kind']==k for r in RESULTS)] for k in dict.fromkeys(r['kind'] for r in RESULTS)}), ensure_ascii=True))
sys.exit(0 if passed == len(RESULTS) and report['sources_unchanged'] else 1)
