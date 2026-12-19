"""기말 시연: 실제 RAG·MCP·감정 응대·안내문 승인을 한 프로세스에서 비교한다.

기본은 실제 모델과 Gemini 임베딩, 사용자 Enter 승인이다.
--offline / --auto-approve는 각각 연습·자동 검증용이며 결과에 명시한다.
원본 students.json은 읽기만 하고 실행별 사본의 mileage 한 필드만 바꾼다.
"""
import argparse
import asyncio
from contextlib import redirect_stdout
from datetime import datetime
import hashlib
import json
from pathlib import Path
import sys
from types import SimpleNamespace
from uuid import uuid4

import config
from domain import read_json
from project import Log,create_runtime,execute_turn

BASE_QUESTION='내 비교과 마일리지가 졸업 기준을 충족하는지 확인하고 부족한 점수를 알려줘.'
ANXIOUS_SUFFIX=' 졸업 준비 때문에 불안해요.'
ANGRY_SUFFIX=' 졸업 준비 중인데 이제야 부족하다니 너무 화나요. 정말 짜증나요.'

def build_sequence(args):
    sequence=[('neutral',BASE_QUESTION,220),('anxious',BASE_QUESTION+ANXIOUS_SUFFIX,220)]
    if getattr(args,'case',None)=='B' or getattr(args,'include_anger',False):
        sequence.append(('angry',BASE_QUESTION+ANGRY_SUFFIX,220))
    return sequence+[('system_changed',BASE_QUESTION,300)]

def digest(path): return hashlib.sha256(path.read_bytes()).hexdigest()

def save_json(path,value):
    tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8')
    tmp.replace(path)

def update_mileage(path,points,student_id='student_001'):
    data=read_json(path)
    row=next(s for s in data['students'] if s['student_id']==student_id)
    before=row['mileage']; row['mileage']=points
    save_json(path,data)
    return {'student_id':student_id,'field':'mileage','before':before,'after':points}

class Tee:
    def __init__(self,terminal,file): self.terminal=terminal; self.file=file
    def write(self,text): self.terminal.write(text); self.file.write(text); self.file.flush(); return len(text)
    def flush(self): self.terminal.flush(); self.file.flush()

def summarize(label,message,out,events):
    audit=out['verified']['audit'] or {}
    mileage=next((r for r in audit.get('items',[]) if r['id']=='mileage'),{})
    analysis=out['analysis']
    return {'case':label,'message':message,'emotion':analysis['emotion'],'emotion_method':analysis['method'],
        'uncertain':analysis['uncertain'],'emotion_evidence':analysis['evidence'],
        'mileage':mileage,'reply':out['reply'],'approval_status':out['status'],
        'issues':out['verified']['issues'],'rag_ids':[d['id'] for d in out['verified']['retrieval']['matches']],
        'retrieval_backend':out['verified']['retrieval'].get('backend'),
        'mcp_called':any(e['event']=='mcp_result' and e['tool']=='check_requirements' for e in events),
        'llm_worker_tools':sorted({e['name'] for e in events if e['event']=='agent_tool'}),
        'opening':out['reply'].splitlines()[0],
        'academic_items':audit.get('items',[])}

async def demonstrate(args,folder):
    case=getattr(args,'case',None);sid='case_B'if case else'student_001'
    source=config.DATA/('case_studies.json'if case else'students.json'); source_hash=digest(source)
    student_file=folder/'students_demo.json'; save_json(student_file,read_json(source)); update_mileage(student_file,220,sid)
    log=Log(evidence=True,path=folder/'events.jsonl')
    log.emit('demo_start',mode='offline_rules' if args.offline else 'live_api',source_sha256=source_hash,
             student_file=str(student_file),human_review=not args.auto_approve)
    cases=[]; change=None
    try:
        async with create_runtime(sid,log,args.offline,args.retrieval,student_file) as (graph,rt):
            options=SimpleNamespace(decision='approve' if args.auto_approve else 'ask')
            sequence=build_sequence(args)
            print('[감정 비교] 같은 가상학생·같은 질문 본문·같은 규정과 점수에서 감정 표현만 추가합니다.')
            print('분노 표현이 있어도 학점·필수요건을 완화하거나 학교의 잘못을 단정하지 않습니다.')
            for i,(label,message,points) in enumerate(sequence,1):
                if label=='system_changed':
                    change=update_mileage(student_file,points,sid)
                    log.emit('demo_system_change',**change)
                    print('\n[시스템 정보 변경 · 가상 시연 사본만]')
                    print(f'같은 가상학생 {sid}의 비교과 마일리지: 220점 → 300점')
                    print('같은 MCP 서버에 다시 조회하며 원본 데이터·규정·질문은 유지합니다.')
                print('\n'+'='*68)
                print(f'시연 {i}/{len(sequence)} · {label} · {sid} · 시스템 비교과 {points}점')
                print('학생 > '+message)
                start=len(log.events)
                out=await execute_turn(graph,rt,message,[],{},options,log)
                result=summarize(label,message,out,log.events[start:]); result['model_online_at_finish']=rt.online
                cases.append(result)
                if not args.offline and not rt.online:
                    print('\n[기말 증명 미완료] 모델 연결이 중단되어 규칙 기반으로 전환됐습니다. 실제 AI 시연으로 제출하지 말고 연결 복구 후 다시 실행하세요.')
                    break
    finally:
        unchanged=digest(source)==source_hash
        report=make_report(cases,change,unchanged,args)
        save_json(folder/'evidence.json',report)
        log.emit('demo_finish',checks=report['checks'],source_unchanged=unchanged)
        print('\n[시연 검증 결과]')
        for name,passed in report['checks'].items(): print(f'{"PASS" if passed else "미완료"}: {name}')
        print('승인 방식: '+('자동 결정(검증용). 영상은 --auto-approve 없이 사용자 Enter 승인을 권장합니다.' if args.auto_approve else '사용자 검토 입력. 학교 졸업 승인·외부 발송 아님.'))
        print('실행 자료: '+str(folder))
    return 0 if all(report['checks'].values()) else 1

def make_report(cases,change,unchanged,args):
    expected=build_sequence(args)
    complete=[c['case']for c in cases]==[label for label,message,points in expected]
    rows={c['case']:c for c in cases}
    base=rows.get('neutral',{});anxious=rows.get('anxious',{});angry=rows.get('angry',{});changed=rows.get('system_changed',{})
    compare=[rows.get(label,{})for label,message,points in expected if label!='system_changed']
    checks={
        f'{len(expected)}개 흐름 완료':complete,
        '각 흐름에서 RAG 근거 확보':complete and all('mileage' in c['rag_ids'] and not c['issues'] for c in cases),
        '각 흐름에서 실제 MCP 조회':complete and all(c['mcp_called'] for c in cases),
        '감정 비교에서 질문 본문 동일':complete and anxious['message']==base['message']+ANXIOUS_SUFFIX,
        '중립·불안 추정과 안내 시작 문장 차이':complete and base['emotion']=='중립' and anxious['emotion']=='불안' and base['opening']!=anxious['opening'],
        '감정 변화에도 판정 동일':complete and all(c['academic_items']==base['academic_items']for c in compare),
        '같은 학생 시스템 220→300 실제 조회':complete and base['mileage'].get('actual')==220 and changed['mileage'].get('actual')==300 and base['message']==changed['message'],
        '비교과 미충족→충족 및 부족 80→0':complete and base['mileage'].get('status')=='미충족' and changed['mileage'].get('status')=='충족' and base['mileage'].get('shortfall')==80 and changed['mileage'].get('shortfall')==0,
        '각 안내문 승인 또는 거절로 재개':complete and all(c['approval_status'] in {'approved','rejected'} for c in cases),
        '원본 가상학생 데이터 보존':unchanged,
    }
    if any(label=='angry'for label,message,points in expected):
        checks['분노 비교에서 질문 본문 동일']=complete and angry['message']==base['message']+ANGRY_SUFFIX
        checks['중립·분노 추정과 안내 시작 문장 차이']=complete and base['emotion']=='중립' and angry['emotion']=='분노' and base['opening']!=angry['opening']
        checks['분노에도 비교과 점수·기준·부족분 유지']=complete and angry['mileage']==base['mileage']
    if not args.offline:
        checks['모든 감정 분석·작성에서 실제 AI 유지']=complete and all(c['model_online_at_finish'] and c['emotion_method']=='LLM 구조화 출력' for c in cases)
        checks['매 흐름에서 감독·문서·시스템 AI 도구 호출']=complete and all({'ask_policy_agent','ask_system_agent','search_policy','check_requirements'}.issubset(c['llm_worker_tools']) for c in cases)
    return {'scope':'기말 데모 동작 증거, 사용자 효과나 전체 질문 정확도의 검증 아님',
        'mode':'offline_rules' if args.offline else 'live_api','human_review':not args.auto_approve,
        'expected_labels':[label for label,message,points in expected],'emotion_messages_are_synthetic':True,
        'approval_is':'안내문 초안 검토이며 학교 졸업 승인·학사시스템 수정·외부 발송 아님',
        'checks':checks,'system_change':change,'cases':cases}

def main():
    p=argparse.ArgumentParser(description='기말 감정·시스템 변경 비교. 사례 B는 중립·불안·분노·시스템 변경 4단계')
    p.add_argument('--offline',action='store_true',help='연습용. 실제 AI 감정 추정 증명으로 제출하지 않음')
    p.add_argument('--auto-approve',action='store_true',help='자동 검증용 승인. 영상 촬영은 생략 권장')
    p.add_argument('--retrieval',choices=['local','cloud'],default='cloud')
    p.add_argument('--case',choices=['B'],help='가상 비교사례 B로 필수 비교 시연. 실제 사례 A는 변경하지 않음')
    p.add_argument('--include-anger',action='store_true',help='기존 가상학생 시연에도 분노 표현 비교 추가. 사례 B는 기본 포함')
    args=p.parse_args()
    if args.offline: args.retrieval='local'
    folder=config.ROOT/'results'/('final_demo_'+datetime.now().strftime('%Y%m%d_%H%M%S')+'_'+uuid4().hex[:4]); folder.mkdir(parents=True)
    print('한신 졸업길잡이 · 기말 비교 시연')
    print('모드: '+('오프라인 연습(LLM 없음)' if args.offline else f'실제 AI {config.MODEL} / 검색 {args.retrieval}'))
    print('원본 students.json은 유지하고 이 실행의 사본만 바꿉니다.')
    try:
        with (folder/'transcript.txt').open('w',encoding='utf-8') as capture:
            with redirect_stdout(Tee(sys.stdout,capture)): return asyncio.run(demonstrate(args,folder))
    except (KeyboardInterrupt,EOFError): print('\n시연을 중단했습니다.'); return 130
    except Exception as e: print(f'시연 실패: {type(e).__name__}. 실행 폴더의 evidence.json·events.jsonl을 확인하세요.'); return 1

if __name__=='__main__': sys.exit(main())
