"""졸업 시점의 조건부 계획. 취득·수강 중·사용자 가정을 분리한다."""
from datetime import date
from math import ceil, isfinite

def valid_term(term):
    return (isinstance(term,dict) and isinstance(term.get('year'),int)
            and not isinstance(term.get('year'),bool) and not isinstance(term.get('semester'),bool)
            and term.get('semester') in (1,2))

def graduation_month(term,additional_semesters=0):
    if not valid_term(term) or additional_semesters<0:return None
    idx=term['year']*2+term['semester']-1+additional_semesters
    year,semester=idx//2,idx%2+1
    return f'{year:04d}-08' if semester==1 else f'{year+1:04d}-02'

def numeric(value):return isinstance(value,(int,float))and not isinstance(value,bool)and isfinite(value)and value>=0

def build_plan(student,rule,items):
    if rule is None:return {'status':'추가 확인','reason':'적용 학번·전공 기준 없음'}
    credits=student.get('credits',{}); pending=student.get('in_progress',{})
    actual={k:credits.get(k)for k in ('total','liberal','common','major','other')}
    current_ok=all(numeric(v)for v in actual.values())and abs(sum(actual[k]for k in ('liberal','common','major','other'))-actual['total'])<0.001
    pending_ok=all(numeric(pending.get(k,0))for k in actual)and abs(sum(pending.get(k,0)for k in ('liberal','common','major','other'))-pending.get('total',0))<0.001
    if not current_ok or not pending_ok or credits.get('basis')not in {'reported_earned','official_recognized'}:
        return {'status':'추가 확인','reason':'취득·수강 중 학점 합계 또는 인정 기준이 불명확하여 시점을 계산하지 않습니다.'}
    projected={k:actual[k]+pending.get(k,0) if numeric(actual[k])and numeric(pending.get(k,0))else None for k in actual}
    required={'total':rule['graduation_credits'],'liberal':35,'major':rule['single']['major']}
    if rule['single'].get('common') is not None:required['common']=rule['single']['common']
    shortages={k:max(v-projected[k],0)if numeric(projected.get(k))else None for k,v in required.items()}
    # 총학점과 세부 영역의 부족분은 중복되므로 단순 합산하지 않는다.
    category_gaps=[shortages.get(k,0)for k in ('liberal','common','major')]
    valid=all(v is not None for v in shortages.values())
    extra=max(shortages['total'],sum(category_gaps))if valid else None
    capacity=student.get('planning_credits_per_semester',18)
    current_term=student.get('current_term'); remaining_semesters=ceil(extra/capacity)if extra is not None and numeric(capacity)and capacity>0 else None
    credit_date=graduation_month(current_term,remaining_semesters)if remaining_semesters is not None else None
    target=student.get('graduation_term')
    blockers=[r['label']for r in items if r['id'].startswith('course:')and r['status'] in {'미충족','추가 확인'}]
    if student.get('mileage') is None or student.get('mileage',0)<300:blockers.append('비교과 점수 확인·충족')
    blockers.extend(['전공필수·대체인정 전체 대조','학과 졸업평가·캡스톤·논문 확인'])
    if not student.get('registration_verified'):blockers.append('등록학기 증빙 확인')
    early=None
    if student.get('early_graduation'):
        sem=student.get('registered_semesters'); gpa=student.get('early_gpa_all_attempts')
        semester_ok=isinstance(sem,int)and not isinstance(sem,bool)and sem in (6,7)
        gpa_ok=numeric(gpa)and 4.2<=gpa<=4.5
        early={'semester_actual':sem,'semester_allowed':[6,7],'gpa_actual':gpa,'gpa_required':4.2,
               'gpa_basis':'전학년 F·재수강·학점포기 포함 평점',
               'numeric_conditions_met':semester_ok and gpa_ok and extra==0,
               'application_state':student.get('early_application_state','신청 여부 미확인'),
               'is_degree_approval':False,'source_ids':['S08']}
        blockers.append('조기졸업 기한 내 신청·신청결과·최종 성적 확인')
        if not semester_ok or not gpa_ok:credit_date=None
    return {'target_graduation':target,'current_term':current_term,
            'current_earned':actual,'in_progress':{k:pending.get(k,0)for k in actual},
            'projected_if_all_pass':projected,'requirements':required,'projected_shortfalls':shortages,
            'additional_credits_lower_bound':extra,'additional_semesters_arithmetic':remaining_semesters,
            'credit_only_candidate_date':credit_date,'early':early,
            'blockers':list(dict.fromkeys(blockers)),
            'assumptions':[f'다음 정규학기부터 학기당 {capacity}학점 계획(학교의 수강 상한을 뜻하지 않음)',
                           '수강 중 과목 전부 이수·인정 가정, 계절학기 미반영',
                           '필수과목 개설·선후수·대체인정·학과 심사로 일정이 더 늦어질 수 있음'],
            'classification_note':student.get('classification_note','이수구분 원자료 사용'),
            'is_degree_approval':False,'status':'조건부 계획·최종 졸업시점 미확정'}

def render_plan(plan):
    if not plan:return []
    if 'current_earned'not in plan:return ['[졸업 계획] '+plan.get('reason','추가 확인 필요')]
    current=plan['current_earned']; future=plan['projected_if_all_pass']; gaps=plan['projected_shortfalls']
    lines=['[목표 졸업학기] '+(plan.get('target_graduation')or'미지정'),
           f"현재 취득 {current['total']}학점 / 수강 중 {plan['in_progress']['total']}학점(취득과 별도)",
           f"전부 이수·인정 가정: 총 {future['total']} · 교양 {future['liberal']} · 전공 {future['major']}학점",
           f"가정 후 부족: 총 {gaps['total']} · 교양 {gaps['liberal']} · 전공 {gaps['major']}학점(중복 합산 금지)",
           '이수구분: '+plan['classification_note']]
    if plan.get('credit_only_candidate_date'):
        lines.append('학점 수만으로 계산한 조건부 후보: '+plan['credit_only_candidate_date']+' (졸업 가능 확정 아님)')
    if plan.get('early'):
        e=plan['early']; lines.append(f"[조기졸업 사전 점검] {e['semester_actual']}학기 / 평점 {e['gpa_actual']} (기준 6·7학기, 4.2 이상)")
        lines.append('수치 조건: '+('충족'if e['numeric_conditions_met']else'미충족 또는 확인 필요')+' / '+e['application_state'])
    lines.extend('계획 가정: '+v for v in plan['assumptions'])
    lines.append('일정 확정 전 확인: '+', '.join(plan['blockers']))
    return lines
