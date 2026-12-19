"""수업 project 흐름으로 두 학생의 연속 대화를 재현. 입력만 사전 작성하고 답변은 런타임에 처리한다."""
import argparse
import asyncio
from contextlib import redirect_stdout
from datetime import datetime
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4
import sys

import config
from case_profiles import session_file
from conversation_support import course_names
from demo_final import Tee,save_json
from project import create_runtime,execute_turn,Log

def build_dialogue(letter,audit):
    names='이랑 '.join(course_names(audit)) or '확인이 필요한 항목'
    first='하, 내 졸업요건 좀 확인해봐. 뭐가 이렇게 복잡해, 짜증나네.'
    if letter=='B':
        return [first,
                '아니, 그런 건 알려준 적도 없는데? 이제 와서 부족하다고 하면 어쩌라는 거야. 진짜 짜증나네.',
                '하, 그럼 뭘 어떻게 하라는 건데? 뭘 먼저 해야 되는지나 말해봐. 진짜 짜증나네.',
                f'그럼 내년에 {names} 다 들어야 된다는 거야? 아직도 이해 안 가고 짜증나네.',
                '아 됐고, 아직도 이해 안 가고 짜증나네. 그냥 담당자랑 직접 얘기하게 연결해줘.']
    if letter=='D':
        return [first,
                '아니, 학점 다 채웠는데 뭘 더 하라는 거야? 그런 건 들은 적도 없는데 진짜 짜증나네.',
                '하, 내 전공 기준부터 다시 말해봐. 그래서 뭘 먼저 챙겨야 되는데? 짜증나네.',
                f'아, 이제 알겠네. 그럼 내년에는 {names} 챙기고, 학과 졸업요건도 따로 확인하면 되는 거지?',
                '오케이, 이제 이해했어. 설명해줘서 고마워.']
    raise ValueError('대화 시연은 B 또는 D만 사용합니다.')

def summarize_turn(message,out,events):
    analysis=out['analysis'];audit=out['verified'].get('audit')or{}
    return {'message':message,'intent':analysis['plan']['intent'],'emotion':analysis['emotion'],
            'emotion_method':analysis['method'],'opening':out['reply'].splitlines()[0],
            'reply':out['reply'],'issues':out['verified']['issues'],'approval_status':out['status'],
            'academic_items':audit.get('items',[]),'rag_ids':[h['id']for h in out['verified']['retrieval']['matches']],
            'retrieval_backend':out['verified']['retrieval'].get('backend'),
            'mcp_called':any(e['event']=='mcp_result'and e['tool']=='check_requirements'for e in events),
            'llm_worker_tools':sorted({e['name']for e in events if e['event']=='agent_tool'}),
            'handoff':out.get('handoff',{})}

def make_report(scenarios,args,source_unchanged):
    checks={'원본 사례 데이터 보존':source_unchanged}
    for case in scenarios:
        letter=case['case'];rows=case['turns'];checked=[r for r in rows if r['intent']!='acknowledge']
        checks[f'{letter}: 5개 발화 완료']=len(rows)==5
        checks[f'{letter}: 후속 질문도 RAG·MCP로 재확인']=bool(checked)and all(r['mcp_called']and r['rag_ids']and not r['issues']for r in checked)
        checks[f'{letter}: 감정 변화에도 동일 이수내역 유지']=bool(checked)and all(r['academic_items']==checked[0]['academic_items']for r in checked)
        checks[f'{letter}: 안내문 승인·거절 후 재개']=bool(rows)and all(r['approval_status']in {'approved','rejected'}for r in rows)
        if letter=='B':
            packet=rows[-1]['handoff']if rows else{}
            checks['B: 지속 분노 표현·추정']=len(rows)==5 and all(r['emotion']=='분노'for r in rows)
            checks['B: 명시적 상담 요청에서만 전환']=len(rows)==5 and rows[-1]['intent']=='handoff'and not any(r['handoff']for r in rows[:-1])and packet.get('status')=='guidance_ready'
            checks['B: 실제 연결·학교 접수로 오인하지 않음']=bool(packet)and packet.get('external_request_sent')is False and packet.get('connection_established')is False and packet.get('receipt_number')is None
        if letter=='D':
            checks['D: 미영광홍 전공 60학점 기준']=bool(checked)and any(r['id']=='major'and r['required']==60 for r in checked[0]['academic_items'])
            checks['D: 학과 지침 실제 검색']=any(any(s.startswith('HSAD-')for s in r['rag_ids'])for r in checked)
            checks['D: 항의에서 이해·감사 입력으로 전환']=len(rows)==5 and all(r['emotion']=='분노'for r in rows[:3])and rows[-1]['intent']=='acknowledge'and rows[-1]['emotion']=='만족'
            checks['D: 감사 후 불필요한 상담 전환 없음']=bool(rows)and not any(r['handoff']for r in rows)
        if not args.offline:
            checks[f'{letter}: 실제 AI 연결 유지']=bool(rows)and all(r['model_online_at_finish']and r['emotion_method']=='LLM 구조화 출력'for r in rows)
            checks[f'{letter}: 실제 조사 감독·워커 호출']=bool(checked)and all({'ask_policy_agent','ask_system_agent','search_policy','check_requirements'}.issubset(r['llm_worker_tools'])for r in checked)
    expected=[args.case]if args.case else['B','D']
    checks['선택한 두 대화 또는 단일 대화 완료']=[r['case']for r in scenarios]==expected and all(len(r['turns'])==5 for r in scenarios)
    return {'mode':'offline_rules'if args.offline else'live_api','human_review':not args.auto_approve,
            'scope':'사전 작성한 두 연속 대화의 동작 검증. 사용자의 실제 분노 감소·이해 향상이나 감정분류 일반 정확도 실험은 아님.',
            'handoff_scope':'로컬 상담 메모 및 공식 문의처 안내. 학교 접수·실시간 상담 연결 없음.',
            'checks':checks,'scenarios':scenarios}

async def demonstrate(args,folder):
    source=config.DATA/'case_studies.json';before=hashlib.sha256(source.read_bytes()).hexdigest()
    student_file=session_file('D');log=Log(evidence=True,path=folder/'events.jsonl');scenarios=[]
    letters=[args.case]if args.case else['B','D']
    print('학생 입력만 사전 작성한 연속 대화입니다. 답변·감정 추정은 실행 시 처리합니다.')
    print('B: 끝까지 항의 → 명시적 담당자 상담 요청 / D: 항의 → 이해·감사')
    print('모드: '+('오프라인 연습 · LLM 없음'if args.offline else'실제 AI · '+config.MODEL))
    try:
        for letter in letters:
            history=[];previous={};turns=[]
            print('\n'+'='*68+f'\n사례 {letter} 연속 대화')
            async with create_runtime('case_'+letter,log,args.offline,args.retrieval,student_file)as(graph,rt):
                audit=await rt.call('check_requirements');messages=build_dialogue(letter,audit)
                row={'case':letter,'department':rt.student['department'],'messages':messages,'turns':turns};scenarios.append(row)
                save_json(folder/f'scenario_{letter}.json',{'case':letter,'messages':messages,'notice':'학생 발화는 사전 작성. 감정과 답변을 강제로 설정하지 않음.'})
                for i,message in enumerate(messages,1):
                    print(f'\n--- 사례 {letter} · 대화 {i}/{len(messages)} ---\n학생 > {message}')
                    start=len(log.events)
                    out=await execute_turn(graph,rt,message,history,previous,SimpleNamespace(decision='approve'if args.auto_approve else'ask'),log)
                    result=summarize_turn(message,out,log.events[start:]);result['model_online_at_finish']=rt.online;turns.append(result)
                    history.append({'user':message,'assistant':out['reply'],'intent':out['analysis']['plan']['intent']});previous=out['analysis']['plan']
                    if not args.offline and not rt.online:
                        failure=next((e for e in reversed(log.events[start:])if e['event']=='model_unavailable'),{})
                        print(f"[중단 원인] 사례 {letter} {i}/5번째 질문 / 단계 {failure.get('stage') or '모델 요청'} / API 상태 {failure.get('api_status') or failure.get('error_type','확인 필요')}")
                        print('현재까지 처리한 결과만 아래에서 점검하며, 나머지 발화와 상담 전환은 아직 실행하지 않았습니다.')
                        print('[실제 AI 시연 미완료] 연결이 중단되어 규칙 기반으로 전환됐습니다.');return 1
    finally:
        unchanged=hashlib.sha256(source.read_bytes()).hexdigest()==before
        report=make_report(scenarios,args,unchanged);save_json(folder/'evidence.json',report)
        print('\n[연속 대화 검증 결과]')
        for name,passed in report['checks'].items():print(('PASS: 'if passed else'미완료: ')+name)
        print('실행 자료: '+str(folder))
        print('대화의 끝맺음은 시연용 입력입니다. 실제 사용자 감정 회복을 측정한 결과는 아닙니다.')
    return 0 if all(report['checks'].values())else 1

def main():
    parser=argparse.ArgumentParser(description='반말·항의성 후속 질문을 포함한 B/D 연속 대화 시연')
    parser.add_argument('--case',choices=['B','D']);parser.add_argument('--offline',action='store_true')
    parser.add_argument('--retrieval',choices=['local','cloud'],default='cloud');parser.add_argument('--auto-approve',action='store_true')
    args=parser.parse_args()
    if args.offline:args.retrieval='local'
    folder=config.ROOT/'results'/('conversation_demo_'+datetime.now().strftime('%Y%m%d_%H%M%S')+'_'+uuid4().hex[:4]);folder.mkdir(parents=True)
    try:
        with (folder/'terminal.txt').open('w',encoding='utf-8')as f,redirect_stdout(Tee(sys.stdout,f)):
            return asyncio.run(demonstrate(args,folder))
    except(KeyboardInterrupt,EOFError):print('시연을 중단했습니다.');return 1
    except Exception as e:print('시연 미완료: '+type(e).__name__+' · results 로그를 확인하세요.');return 1

if __name__=='__main__':sys.exit(main())
