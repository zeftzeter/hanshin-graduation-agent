"""공식 PDF 표를 출처/학번별로 정리한다. 졸업 판정 프로그램은 아니다."""
from pathlib import Path
import hashlib
import json
import re
import pymupdf

ROOT = Path(__file__).resolve().parent
SRC = ROOT / 'sources'
DATE = '2026-11-27'

def clean(value):
    return re.sub(r'\s+', '', value or '')

def dump(name, value):
    (ROOT / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

sources = [
    {'id':'S01', 'title':'한신대학교 졸업 안내', 'url':'https://www.hs.ac.kr/kor/4935/subview.do'},
    {'id':'S02', 'title':'졸업학점 2019~2022학번', 'url':'https://www.hs.ac.kr/sites/kor/files/graduateCredit(졸업학점2019~2022학번).pdf', 'file':'sources/graduation_2019~2022.pdf'},
    {'id':'S03', 'title':'졸업학점 2023~2025학번', 'url':'https://www.hs.ac.kr/sites/kor/files/graduateCredit(졸업학점2023~2025학번).pdf', 'file':'sources/graduation_2023~2025.pdf'},
    {'id':'S04', 'title':'2025~2026학년도 대학 요람', 'url':'https://www.hs.ac.kr/sites/kor/files/한신대 25-26 대학 요람.pdf', 'file':'sources/handbook_2025_2026.pdf', 'pages_reviewed':[169,171,172,244,245,247,248,249,254,290,291,336,337,338]},
    {'id':'S05', 'title':'비교과과정 졸업인증', 'url':'https://www.hs.ac.kr/kor/4938/subview.do'},
    {'id':'S06', 'title':'복수전공 안내', 'url':'https://www.hs.ac.kr/kor/4925/subview.do'},
    {'id':'S07', 'title':'부전공 안내', 'url':'https://www.hs.ac.kr/kor/4927/subview.do'},
    {'id':'S08', 'title':'조기졸업 안내', 'url':'https://www.hs.ac.kr/kor/4937/subview.do'},
    {'id':'S09', 'title':'AI·SW학 교육과정 (조회된 2025년)', 'url':'https://www.hs.ac.kr/kor/16873/subview.do'},
    {'id':'S10', 'title':'대학요람 내려받기 안내', 'url':'https://www.hs.ac.kr/kor/4881/subview.do'},
    {'id':'S11', 'title':'비교과 가이드북 및 이룸시스템 매뉴얼 배포 학사공지', 'url':'https://www.hs.ac.kr/kor/4956/subview.do?enc=Zm5jdDF8QEB8JTJGYmJzJTJGa29yJTJGMjc0JTJGMTY4MzI5JTJGYXJ0Y2xWaWV3LmRvJTNG'},
]
for source in sources:
    source['checked_on'] = DATE
    if 'file' in source:
        source['sha256'] = hashlib.sha256((ROOT/source['file']).read_bytes()).hexdigest()

records=[]
d=pymupdf.open(SRC/'graduation_2019~2022.pdf')
college=''; department=''
for row in d[3].find_tables().tables[0].extract()[2:]:
    if row[0]: college=clean(row[0])
    if row[1]: department=clean(row[1])
    track=clean(row[2] or row[3])
    # 같은 학부의 복수 트랙에 걸친 병합 셀: 학점을 새 행으로 복제하지 않는다.
    if row[5] is None:
        assert records[-1]['department']==department
        records[-1]['tracks'].append(track)
        continue
    records.append({'cohort':2022,'college':college,'department':department,'tracks':[track] if track else [],
        'single':{'common':None,'major':int(row[5]),'total':int(row[5])},
        'multiple':{'major_credits_in_official_table':int(row[6]),'first_common':None,'first_major':None,'first_total_derived':None,'second_major':None},
        'graduation_credits':int(row[7]),'mandatory_multiple_major':department=='글로벌비즈니스학부',
        'source_id':'S02','page':4,'status':'verified_credit_table',
        'note':'2022 표의 단일/복수 전공학점 열을 보존. 계열공통 분리 열은 없음. 복수전공 승인 시 적용 교육과정은 별도 확인.'})

def modern(page, cohort, source_id, page_number, offset, start):
    group=college=''; common=first_common=first_major=second=None
    for row in page.find_tables().tables[0].extract()[start:]:
        if row[0]: group=clean(row[0])
        if row[1]: college=clean(row[1])
        name=clean(row[2]).replace('K문화예술학-', 'K-문화예술학')
        if not name: continue
        # 병합된 계열공통/다전공 셀은 동일 표에서 위 행의 값을 이어받는다.
        if row[offset] is not None: common=int(row[offset])
        if row[offset+3] is not None: first_common=int(row[offset+3])
        if row[offset+4] is not None: first_major=int(row[offset+4])
        if row[offset+5] is not None: second=int(row[offset+5])
        tracks='\n'.join(v for v in row[3:offset-1] if v)
        r={'cohort':cohort,'admission_group':group,'college':college,'department':name,
           'tracks':tracks.splitlines() if tracks else [],
           'single':{'common':common,'major':int(row[offset+1]),'total':int(row[offset+2])},
           'multiple':{'first_common':first_common,'first_major':first_major,
                       'first_total_derived':first_common+first_major,'second_major':second},
           'graduation_credits':int(row[offset+6]),'source_id':source_id,'page':page_number,
           'status':'verified_credit_table','note':'제1전공 합계는 공통+전공의 산술 합계. 두 항목 각각 충족해야 하며 상호 대체를 의미하지 않음.'}
        assert r['single']['common']+r['single']['major']==r['single']['total']
        records.append(r)

d=pymupdf.open(SRC/'graduation_2023~2025.pdf')
for i,year in enumerate([2023,2024,2025]):
    modern(d[i],year,'S03',i+1,6 if year==2025 else 5,5 if year==2025 else 4)
d=pymupdf.open(SRC/'handbook_2025_2026.pdf')
modern(d[290],2026,'S04',291,5,5)

dump('sources.json', sources)
dump('major_credit_rules.json', {'version':'0.2','checked_on':DATE,'scope':'2022~2026 공식 최소 전공학점 표. 필수과목/학과별 졸업평가는 별도 확인 필요.',
    'full_degree_eligibility_supported':False,
    'companion_required_files':['scope_2022_onward.json','department_rules.json','department_coverage.json','special_cases_coverage.json'],
    'null_meaning':'공식 열이 없거나 이 데이터에서 확정하지 않음. 0 또는 면제로 해석 금지.',
    'cohort_selection':'입학학번이 기본. 편입/전과/복수/융합전공은 적용시기 규칙과 승인내역 확인 후 선택.',
    'records':records})

lines=['# 학번별 최소 전공학점 대조표', '', f'확인일: {DATE}. 공식 표의 학점 수치를 정리한 자료이며, 과목 이수·졸업평가까지 확인한 최종 졸업사정표는 아니다.', '',
       '**학교 학칙상 2025 신입학생부터 다전공이 필수이며 정원외 외국인 유학생은 제외한다(S04 169쪽). 단일전공 학점표가 다전공 의무 면제를 뜻하지 않는다. 학과별 추가요건은 한신대_학과별_졸업요건_2022이후.md와 함께 확인한다.**','',
       '2022의 복수 열과 2023년 이후의 제1·제2전공 열은 구조가 다르다. 빈 값은 0이 아니다. 전공명 변경은 자동으로 같은 전공으로 간주하지 않는다.', '']
for year in [2022,2023,2024,2025,2026]:
    rr=[r for r in records if r['cohort']==year]
    lines += [f'## {year}학번', '', f"출처: {rr[0]['source_id']} PDF {rr[0]['page']}쪽. 병합 셀은 같은 표의 적용 범위로 풀어 적었다.", '']
    if year==2022:
        lines += ['| 대학 | 학과·학부 / 트랙 | 단일전공 | 복수 열 | 총 졸업학점 | 비고 |','|---|---|---:|---:|---:|---|']
        for r in rr:
            label=r['department']+(' / '+'·'.join(r['tracks']) if r['tracks'] else '')
            lines.append(f"| {r['college']} | {label} | {r['single']['total']} | {r['multiple']['major_credits_in_official_table']} | {r['graduation_credits']} | {'복수전공 의무: 주석 확인' if r['mandatory_multiple_major'] else ''} |")
        lines += ['', '글로벌비즈니스학부는 타 학과 복수전공을 하지 않으면 학부 내 지정 2개 전공을 각각 36학점씩 이수한다. 원문 트랙명과 주석의 전공 명칭이 달라 실제 학적·승인전공을 확인한다. 위 단일 36만으로 졸업요건을 충족하는 구조가 아니다.', '']
    else:
        lines += ['| 대학 | 전공 | 단일: 공통 | 단일: 전공 | 단일 합계 | 복수 제1: 공통 | 복수 제1: 전공 | 제1 산술합계 | 제2전공 | 총 졸업학점 |','|---|---|---:|---:|---:|---:|---:|---:|---:|---:|']
        for r in rr:
            s=r['single'];m=r['multiple']
            lines.append(f"| {r['college']} | {r['department']} | {s['common']} | {s['major']} | {s['total']} | {m['first_common']} | {m['first_major']} | {m['first_total_derived']} | {m['second_major']} | {r['graduation_credits']} |")
        if year>=2025:
            lines += ['', '자유전공학부: 계열공통 12학점 이상과 배정 전공의 전공학점 이수. 초과 전공학점을 부족한 계열공통으로 인정할 수 있다는 주석이 있다. 배정·인정내역 확인 후 적용한다.', '']
        lines += ['', '트랙 명칭은 major_credit_rules.json 및 공식 PDF 참조. 복수전공 제1의 공통과 전공을 각각 확인한다.', '']
lines += ['## 출처', '']
for s in sources:
    lines.append(f"- {s['id']}: [{s['title']}]({s['url'].replace(' ','%20').replace('(','%28').replace(')','%29')})")
(ROOT/'학번별_전공학점표.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
print(json.dumps({'records':len(records),'by_cohort':{y:sum(r['cohort']==y for r in records) for y in [2022,2023,2024,2025,2026]}},ensure_ascii=False))
