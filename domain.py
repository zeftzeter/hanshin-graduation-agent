"""LLM과 무관한 졸업요건 대조. 원본 연구 자료의 미확인 항목을 면제로 바꾸지 않는다."""
import copy
import json
from functools import lru_cache
from pathlib import Path
import config

PASS, FAIL, UNKNOWN, EXEMPT = '충족', '미충족', '추가 확인', '해당 없음'

def read_json(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))

@lru_cache(maxsize=1)
def reference_data():
    sources = read_json(config.STANDARDS / 'sources.json') + read_json(config.STANDARDS / 'department_sources.json')
    return {'credits': read_json(config.STANDARDS / 'major_credit_rules.json')['records'],
            'departments': read_json(config.STANDARDS / 'department_rules.json')['rules'],
            'sources': {s['id']: s for s in sources}}

def sources_for(ids):
    return [{k:v for k,v in reference_data()['sources'][sid].items()
             if k in {'id','title','url','checked_on','revision_or_publication'}}
            for sid in dict.fromkeys(ids) if sid in reference_data()['sources']]

def students(student_file=None):
    return read_json(Path(student_file) if student_file else config.DATA / 'students.json')['students']

def get_student(student_id,student_file=None):
    row = next((s for s in students(student_file) if s['student_id'] == student_id), None)
    return copy.deepcopy(row) if row else None

def list_demo_students(student_file=None):
    return [{k:s[k] for k in ('student_id','name','cohort','department','scenario')} for s in students(student_file)]

def find_credit_rule(cohort, department):
    # 과거 학과와 현재 학과를 이름 유사성으로 합치지 않는다.
    matches = [r for r in reference_data()['credits'] if r['cohort']==cohort and r['department']==department]
    return copy.deepcopy(matches[0]) if len(matches)==1 else None

def audit_student(student):
    if not student:
        return {'error':'없는 가상 학생 ID', 'status':UNKNOWN}
    s = copy.deepcopy(student)
    rows = []
    def item(key,label, actual=None, required=None, refs=(), note='', state=None):
        valid = isinstance(actual,(int,float)) and not isinstance(actual,bool) and actual >= 0
        if state is None:
            state = (PASS if actual >= required else FAIL) if valid and required is not None else UNKNOWN
        rows.append({'id':key,'label':label,'status':state,'actual':actual,'required':required,
            'shortfall':max(required-actual,0) if state in {PASS,FAIL} and valid and required is not None else None,
            'source_ids':list(refs),'note':note})
    year=s.get('cohort'); rule=find_credit_rule(year,s.get('department'))
    planning=s.get('audit_stage')=='planning' and s.get('case_study') is True
    normal = (s.get('entry_type')=='신입학' and s.get('curriculum_cohort')==year
              and s.get('major_type')=='단일' and s.get('nationality_type')=='내국인'
              and s.get('college_type')=='일반대학' and s.get('changed_major') is False
              and s.get('early_graduation') is False and s.get('special_program') is False
              and s.get('disabled_student') is False and s.get('rule_conflict') is False
              and s.get('graduation_term_confirmed') is True)
    if planning:
        # 계획 모드에서는 졸업학기 미확정·조기졸업 준비를 표시하면서 부분 점검한다.
        # 명시된 편입·전과·복수전공·특례·충돌은 여전히 자동 계산하지 않는다.
        normal=(s.get('entry_type')=='신입학' and s.get('curriculum_cohort')==year
                and s.get('major_type')=='단일' and s.get('college_type')=='일반대학'
                and not any(s.get(k) is True for k in ('changed_major','special_program','rule_conflict'))
                and s.get('nationality_type')!='외국인')
    supported = isinstance(year,int) and not isinstance(year,bool) and 2022 <= year <= 2026 and rule is not None
    if not normal or not supported:
        item('scope','적용 교육과정 확인',refs=('S01','S04'),state=UNKNOWN,
             note='현재 개인 계산은 2022~2026학번 일반대학·내국인·신입학·단일전공·전과/특례 없음·졸업학기 확인에 한정합니다. 학적 변경·예외·자료 충돌은 담당자 확인이 필요합니다.')
        return finish(s,rows,rule)
    if planning:
        item('planning_scope','사전 계획의 적용 조건·증빙 확인',state=UNKNOWN,refs=('S01','S04'),
             note='계획 사례의 일부 학적·필수·승인 증빙은 미확인입니다. 수치 대조와 목표 시점은 조건부이며 최종 졸업 판정이 아닙니다.')
    item('semesters','정규 등록학기',s.get('registered_semesters'),6 if planning and s.get('early_graduation') else 8,
         ('S08',)if planning and s.get('early_graduation')else('S01',),
         note='사용자 진술에 따른 학년·학기. 공식 등록학기 확인 필요.'if planning and not s.get('registration_verified')else'',
         state=UNKNOWN if planning and not s.get('registration_verified')else None)
    credits=s.get('credits',{}); total=credits.get('total'); liberal=credits.get('liberal')
    cap = 49 if year==2022 else 45
    basis=credits.get('basis'); effective_total=None
    note='학교가 인정한 총학점을 사용하며 교양 초과분을 중복 차감하지 않습니다.'
    def numeric(x): return isinstance(x,(int,float)) and not isinstance(x,bool) and x>=0
    components=[credits.get(k) for k in ('liberal','common','major','other')]
    sums_ok = numeric(total) and all(numeric(v) for v in components) and abs(sum(components)-total)<0.001
    if planning and basis=='reported_earned' and sums_ok and numeric(liberal) and liberal<=cap:
        effective_total=total
        note='성적표 총 취득학점의 사전 대조입니다. 이수구분 변경은 사용자가정이며 졸업사정 인정 합계 확정이 아닙니다.'
    elif basis=='official_recognized' and sums_ok and numeric(liberal) and liberal<=cap:
        effective_total=total
    elif basis=='raw_earned' and sums_ok and credits.get('raw_adjustments_complete') is True:
        excluded=credits.get('other_excluded')
        if numeric(excluded) and max(liberal-cap,0)+excluded<=total:
            effective_total=max(total-max(liberal-cap,0)-excluded,0)
            note=f'원시 취득 {total}학점에서 교양 상한 초과 {max(liberal-cap,0)}학점과 별도 제외 {excluded}학점을 한 번 차감했습니다.'
        else:
            note='원시학점에서 제외할 학점의 값이나 범위가 모순되어 인정 총학점을 확정하지 않습니다.'
    else:
        note='합계의 인정/원시 구분, 세부 합계 일치, 상한 반영 여부를 확인해야 합니다.'
    item('total','취득학점 사전 대조'if planning and basis=='reported_earned'else'졸업 인정 총학점',effective_total,rule['graduation_credits'],('S01',rule['source_id']),note)
    item('liberal','교양 인정학점',min(liberal,cap) if numeric(liberal) else None,35,('S01','S04'),f'최소 35학점, 일반 적용 상한 {cap}학점. 과목별 필수는 별도 확인합니다.')
    single=rule['single']; ref=(rule['source_id'],)
    locator=f"{rule['source_id']} {rule['page']}쪽 / {year}학번 {rule['department']} 단일전공"
    if single.get('common') is not None:
        item('common','계열공통 학점',credits.get('common'),single['common'],ref,locator)
    item('major','전공 학점',credits.get('major'),single.get('major'),ref,locator)
    counts=s.get('completed_requirements',{})
    reqs={'채플':4,'성서관련':1,'기독교관련':1,'대학생활길잡이':1,'사회생활길잡이':1,'진로와상담':4}
    if year >= 2023:
        reqs.update({'글쓰기의기초':1,'컴퓨팅사고와SW코딩':1,'Essential English':1})
    if year >= 2025: reqs['AI아트코딩과윤리']=1
    for label,count in reqs.items():
        item('course:'+label,label+' 이수 과목 수',counts.get(label),count,('S01','S04'),'2025~2026 대학요람 336~337쪽. 사례 데이터의 이수 횟수이며 개인 대체인정은 별도 확인합니다.')
    item('mileage','비교과 누적 마일리지',s.get('mileage'),300,('S05','S11'),'프로그램 완료·만족도 조사 후 적립된 점수를 사용합니다.')
    if year>=2025:
        completed=s.get('multiple_requirement_completed')
        item('multiple','2025학번 이후 다전공 의무',state=PASS if completed is True else FAIL if completed is False else UNKNOWN,
             refs=('S04',),note='대학요람 169쪽 학칙 제33조 제7항. 승인된 복수·융합·부·마이크로·특화·동일전공 내 세부전공 이수 여부를 별도 확인합니다.')
    item('curriculum_complete','전공필수·대체인정 전체 대조',state=UNKNOWN,refs=('S01','S04'),
         note='해당 교육과정의 필수과목 전체 목록 및 대체·중복인정 자료가 아직 완전하지 않습니다. 학점 합계로 대신 판정하지 않습니다.')
    dept_refs = ('D01',) if '컴퓨터공학' in s['department'] else ('D05','D06') if s['department']=='AI·SW학' or s['department']=='소프트웨어' else ('D09','D10','D11') if '미디어영상광고홍보' in s['department'] else ('S04',)
    item('department_evaluation','학과 졸업평가·논문·작품·시험',state=UNKNOWN,refs=dept_refs,
         note='지침의 적용·경과조항과 개인별 합격·승인 증빙을 담당자와 확인해야 합니다.')
    result=finish(s,rows,rule)
    if planning:
        from graduation_planning import build_plan
        result['graduation_plan']=build_plan(s,rule,rows)
        result['classification_note']=s.get('classification_note','원자료 이수구분 사용')
        if s.get('early_graduation'):
            result['sources']=sources_for([sid for r in rows for sid in r['source_ids']]+['S08'])
    return result

def finish(s,rows,rule):
    missing=[r for r in rows if r['status']==FAIL]; unknown=[r for r in rows if r['status']==UNKNOWN]
    return {'student_id':s['student_id'],'name':s['name'],'cohort':s['cohort'],'department':s['department'],
        'fictional':s.get('fictional',True),'reference_date':config.REFERENCE_DATE,
        'status':FAIL if missing else UNKNOWN if unknown else '확인 범위 내 충족',
        'items':rows,'unmet_count':len(missing),'unknown_count':len(unknown),
        'credit_rule':rule,'sources':sources_for([sid for r in rows for sid in r['source_ids']]),
        'notice':('실제 성적자료와 사용자 지정 가정을 분리한 사전 계획입니다. 이수구분 변경 승인·수강 중 학점 인정·최종 졸업 판정은 별도 확인합니다.'
                  if s.get('fictional') is False else '가상 데이터 기반 사전 점검입니다. 최종 졸업 판정은 학교 졸업사정에 따릅니다.')}

def check_requirements(student_id,student_file=None):
    return audit_student(get_student(student_id,student_file))
