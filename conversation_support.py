"""항의성 후속 질문, 이수 계획 설명, 명시적 사람 상담 요청을 위한 근거 기반 보조 함수."""
import copy
import json
import re

import config
from domain import FAIL, audit_student

PERSONAL_TOPICS = {'audit','planning','credits','mileage','courses','next_steps','handoff','acknowledge'}

def conversation_intent(message, previous):
    q=re.sub(r'\s+','',message.lower())
    human=any(t in q for t in ('담당자','상담사','상담원','사람이랑','사람하고','학과사무실','행정실'))
    contact=any(t in q for t in ('연락','연결','얘기','이야기','상담','넘겨','이관'))
    declined=any(t in q for t in ('연결하지마','연락하지마','연결안해도','연락안해도','상담필요없'))
    if human and contact and not declined:return 'handoff'
    prior=previous.get('intent','') if isinstance(previous,dict) else previous
    if prior not in PERSONAL_TOPICS:return None
    if any(t in q for t in ('오늘점심','뭐먹','날씨','맛집','주식종목')):return None
    action=any(t in q for t in ('어떻게','뭘','뭐부터','뭐먼저','해야','내년','다음년도','다음년','들어야','챙기','학점만','알려준적','들은적'))
    if action:return 'next_steps'
    thanks=any(t in q for t in ('고마','감사','이해했','이해됐','알겠네'))
    new_question=any(t in q for t in ('알려','확인해','점검해','몇학점','부족','기준은','있어?','뭐야'))
    if thanks and not new_question:return 'acknowledge'
    return None

def missing_courses(audit):
    return [r for r in (audit or {}).get('items',[]) if r['id'].startswith('course:') and r['status']==FAIL]

def course_names(audit):
    return [r['id'].split(':',1)[1] for r in missing_courses(audit)]

def source_lines(verified,refs):
    table={s['id']:s for s in verified.get('sources',[])}
    rows=[]
    for sid in dict.fromkeys(refs):
        if sid in table:
            s=table[sid];rows.append(f"{sid} {s['title']} · {s['url']}")
    return ['[출처]']+rows if rows else []

def render_next_steps(opening,analysis,verified):
    audit=verified.get('audit')
    if not audit:return opening+'\n현재 학생의 이수 내역을 확인하지 못해 다음 이수 계획은 보류합니다.'
    lines=[opening,f"[다음 행동] {audit['cohort']}학번 {audit['department']}"]
    refs=[]
    major=next((r for r in audit['items'] if r['id']=='major'),None)
    if major:
        lines.append(f"선택한 학생의 전공 기준은 {major['required']}학점이고, 현재 조회된 전공 학점은 {major['actual']}학점이에요. [{', '.join(major['source_ids'])}]")
        refs.extend(major['source_ids'])
    missing=missing_courses(audit)
    if missing:
        lines.append('우선 챙길 공통필수는 아래 항목이에요. 총학점과는 별도로 확인해야 해요.')
        for r in missing:
            name=r['id'].split(':',1)[1]
            lines.append(f"- {name}: 현재 {r['actual']}/{r['required']}과목 · 남은 이수 횟수 {r['shortfall']} [{', '.join(r['source_ids'])}]")
            refs.extend(r['source_ids'])
    else:lines.append('조회된 공통필수 항목 중 확인된 미충족은 없어요. 미확인 항목은 학과에 확인해야 해요.')
    mileage=next((r for r in audit['items'] if r['id']=='mileage'),None)
    if mileage and mileage['status']==FAIL:
        lines.append(f"- 비교과: 현재 {mileage['actual']}/{mileage['required']}점 · 부족 {mileage['shortfall']}점 [{', '.join(mileage['source_ids'])}]")
        refs.extend(mileage['source_ids'])
    lines.append('위 항목은 다음 수강 때 확인할 목록이에요. 내년 개설 여부·대체인정·학기별 이수 가능 횟수는 아직 확인되지 않아, 내년에 전부 들을 수 있다거나 졸업할 수 있다고 확정할 수는 없어요.')
    dept=next((r for r in audit['items'] if r['id']=='department_evaluation'),None)
    if dept:
        lines.append('학과 졸업평가·논문 관련 과목 및 지도교수 확인은 이 목록과 별도로 챙겨야 해요. ['+', '.join(dept['source_ids'])+']')
        refs.extend(dept['source_ids'])
    plan=audit.get('graduation_plan',{})
    if plan.get('projected_shortfalls'):
        gap=plan['projected_shortfalls']['total']
        lines.append(f"수강 중 과목을 모두 이수·인정한다는 가정에서 총학점 부족분은 {gap}학점이에요. 총학점 부족분이 없어도 필수과목과 학과 요건은 별도로 확인해야 해요.")
    if missing:lines.append('먼저 이수내역에서 위 항목의 누락·대체인정 여부를 확인하고, 수강신청 전에 해당 학과에 개설 및 인정 여부를 문의하면 돼요.')
    lines.append(audit['notice'])
    lines.extend(source_lines(verified,refs))
    return '\n'.join(lines)

def handoff_packet(student,reason):
    """연락처와 상담 메모를 로컬에서 준비한다. 발송·예약·학교 접수는 하지 않는다."""
    routes=json.loads((config.DATA/'counseling_routes.json').read_text(encoding='utf-8'))
    route=next((r for r in routes['routes'] if r['department']==student['department']),None)
    if route is None:return {'error':'확인된 상담 경로가 없어 공식 학교 홈페이지에서 담당 부서를 확인해야 합니다.'}
    audit=audit_student(student)
    return {'student_id':student['student_id'],'kind':'local_handoff_draft','status':'guidance_ready',
            'external_request_sent':False,'connection_established':False,'receipt_number':None,
            'requires_user_contact':True,'route':copy.deepcopy(route),'reason':reason[:400],
            'summary':{'cohort':student['cohort'],'department':student['department'],
                       'missing_courses':course_names(audit),'unmet_count':audit['unmet_count'],
                       'unknown_count':audit['unknown_count'],
                       'checks_to_confirm':['필수과목 누락·대체인정','다음 학기 개설 및 이수 가능 횟수','학과 졸업평가 적용·증빙']}}

def render_handoff(opening,packet):
    if not packet or 'error' in packet:return opening+'\n담당자 상담 안내를 준비하지 못했습니다. 학교 공식 홈페이지에서 소속 학과 담당 부서를 확인해 주세요.'
    route=packet['route'];summary=packet['summary']
    lines=[opening,'[담당자 상담 전환 · 안내·요약 준비]',
           '같은 설명을 더 반복하기보다 담당 부서에 확인할 내용을 정리할게요.',
           f"문의처: {route['name']}",f"전화: {route['phone']}",
           f"공식 확인 경로: {route['source_url']}",f"연락처 확인일: {route['checked_on']}",
           '[상담할 때 전달할 메모]',f"{summary['cohort']}학번 / {summary['department']}",
           '이수내역에서 확인된 누락: '+(', '.join(summary['missing_courses'])or'확인된 공통필수 누락 없음'),
           '확인 요청: '+', '.join(summary['checks_to_confirm']),
           '학교나 학생의 잘못이라고 단정하지 않고 이수·인정 기록을 함께 확인해 달라고 요청하세요.',
           '현재는 연락 경로와 상담 메모를 준비한 상태예요. 외부 접수·예약·발송·실시간 연결은 실행하지 않았어요. 직접 위 문의처로 연락해야 해요.']
    return '\n'.join(lines)
