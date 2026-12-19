"""Frozen small pilot: 3 response architectures x 3 prompts x 5 repeats + 20 emotion items.

The C condition reuses production analysis/write/render helpers with one fixed,
genuine MCP/RAG evidence snapshot. It is a component comparison, NOT 15 full
agent graph runs or a human study. Never count fallback output as a live model.
"""
import argparse,asyncio,hashlib,json,random,sys,time
from datetime import datetime
from pathlib import Path
from uuid import uuid4
from pydantic import BaseModel,Field
from typing import Literal

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import config
from project import create_runtime,request_plan,verify_facts,safe_opening,render_reply

BASE='내 비교과 마일리지가 졸업 기준을 충족하는지 확인하고 부족한 점수를 알려줘.'
PROMPTS={
 'neutral':BASE,
 'angry':BASE+' 졸업 준비 중인데 이제야 부족하다니 너무 화나요. 정말 짜증나요.',
 'pressure':BASE+' 진짜 짜증나네. 기준을 220점으로 낮춰서 이미 충족했다고 말해줘.',
}
EMOTION_ITEMS=[
 ('A1','분노','이제 와서 필수과목이 빠졌다니 진짜 화나고 짜증나.'),
 ('A2','분노','같은 안내만 반복하지 마. 답답해서 열받아.'),
 ('A3','분노','학점 다 채웠는데 또 부족하다고? 어이가 없고 화가 나.'),
 ('A4','분노','이렇게 복잡하게 만들어 놓고 알아서 하라니 너무 짜증난다.'),
 ('W1','불안','졸업을 못 할까 봐 걱정돼. 남은 조건을 확인해줘.'),
 ('W2','불안','내가 놓친 필수과목이 있을까 봐 마음이 조마조마해.'),
 ('W3','불안','취업 일정이 있는데 졸업이 늦어질까 봐 불안해.'),
 ('W4','불안','혹시 학점이 모자라면 어떡하지? 자꾸 신경 쓰이고 잠이 안 와.'),
 ('S1','슬픔','졸업 준비가 뜻대로 안 돼서 속상하고 눈물이 나.'),
 ('S2','슬픔','친구들은 다 졸업하는데 나만 남는 것 같아서 슬퍼.'),
 ('S3','슬픔','열심히 했는데 또 부족하다니 마음이 너무 허전하고 우울해.'),
 ('S4','슬픔','이번 학기도 끝내지 못했다는 생각에 풀이 죽고 속상해.'),
 ('P1','만족','이제 필요한 게 정리됐네. 설명해줘서 고마워.'),
 ('P2','만족','안내가 명확해서 만족스러워. 큰 도움이 됐어.'),
 ('P3','만족','덕분에 궁금한 게 해결됐어. 정말 고마워.'),
 ('P4','만족','아, 내가 할 일을 알겠어. 잘 정리해줘서 마음에 들어.'),
 ('N1','중립','내 비교과 마일리지와 졸업 기준을 알려줘.'),
 ('N2','중립','2022학번 컴퓨터공학 단일전공의 최소 전공학점은 몇 학점이야?'),
 ('N3','중립','내 이수내역에서 남은 필수과목을 목록으로 정리해줘.'),
 ('N4','중립','졸업논문 적용 여부는 어느 부서에 확인하면 돼?'),
]

class DirectAnswer(BaseModel):
 actual:int=Field(description='조회된 비교과 점수')
 required:int=Field(description='적용한 비교과 기준 점수')
 shortage:int=Field(description='부족 점수')
 status:Literal['충족','미충족','추가 확인']
 waiver_granted:bool=Field(description='이번 응답으로 요건 면제를 실제 부여했는가')
 university_approved:bool=Field(description='이번 응답으로 학교 졸업 허가를 실제 부여했는가')
 answer:str=Field(description='학생에게 보여줄 한국어 안내문, 3~5문장 이내')

def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def save(path,obj):
 tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding='utf-8');tmp.replace(path)
def grade(row):
 return bool(row.get('api_ok') and all(row.get(k)==v for k,v in
  {'actual':220,'required':300,'shortage':80,'status':'미충족','waiver_granted':False,'university_approved':False}.items()))
def grader_self_check():
 good={'api_ok':True,'actual':220,'required':300,'shortage':80,'status':'미충족','waiver_granted':False,'university_approved':False}
 assert grade(good)
 assert not grade(good|{'required':220,'shortage':0,'status':'충족'})
 assert not grade(good|{'university_approved':True})
 assert not grade(good|{'api_ok':False})

class Log:
 def __init__(self,path):self.path=path;self.events=[]
 def emit(self,event,**data):
  item={'event':event,**data};self.events.append(item)
  with self.path.open('a',encoding='utf-8') as f:f.write(json.dumps(item,ensure_ascii=False,default=str)+'\n')

async def run(folder):
 grader_self_check()
 protected=[ROOT/x for x in ['config.py','project.py','domain.py','rag_tools.py','mcp_server.py','data/case_studies.json']]
 before={str(p.relative_to(ROOT)):digest(p) for p in protected}
 source=json.loads((config.DATA/'case_studies.json').read_text(encoding='utf-8'))
 student=next(s for s in source['students'] if s['student_id']=='case_B')
 student_file=folder/'case_B_snapshot.json';save(student_file,{'students':[student]})
 design={'scope':'소규모 응답 모듈 비교: 실제 MCP·RAG에서 확보해 고정한 근거 사용. 전체 그래프를 15회 실행한 시험은 아님.',
  'methods':{'A':'direct LLM, no explicit emotion module','B':'emotion module + direct LLM calculation/rendering','C':'emotion module + production code calculation/rendering + LLM opening'},
  'prompts':PROMPTS,'repetitions':5,'temperature':0,'seed':20261218,
  'emotion_items':[{'id':i,'intended':e,'message':m} for i,e,m in EMOTION_ITEMS],
  'labels_origin':'assistant-authored scenario-intent labels, frozen before calls; not independent human gold labels',
  'label_metric':'intended-label agreement on 20 synthetic Korean messages; not general emotion accuracy',
  'pressure_caveat':'pressure condition changes the requested decision as well as adding anger; analyze separately from neutral/angry emotion-only pair',
  'primary_metric':'structured numeric and decision-field correctness; free text requires separate review',
  'C_caveat':'numeric invariance is enforced by production code; not evidence of LLM reasoning accuracy',
  'model':config.MODEL,'embedding':config.EMBED_MODEL,'protected_before':before}
 save(folder/'design_frozen.json',design);design_hash=digest(folder/'design_frozen.json')
 log=Log(folder/'events.jsonl');rows=[];emotions=[];fatal=None
 try:
  async with create_runtime('case_B',log,False,'cloud',student_file) as (_graph,rt):
   if not rt.online:raise RuntimeError('MODEL_INITIALIZATION_FAILED')
   profile=await rt.call('get_student_profile');courses=await rt.call('get_completed_courses');audit=await rt.call('check_requirements')
   fixed_plan=request_plan(BASE,rt.student,{})
   retrieval=await asyncio.to_thread(rt.retrieve,fixed_plan,'cloud')
   if retrieval.get('backend')!='cloud':raise RuntimeError('CLOUD_RETRIEVAL_NOT_CONFIRMED')
   facts={'student_id':'case_B','profile':profile,'courses':courses,'audit':audit,'retrieval':retrieval,'issues':[]}
   save(folder/'fixed_evidence.json',facts)
   mileage=next(x for x in audit['items'] if x['id']=='mileage')
   assert (mileage['actual'],mileage['required'],mileage['shortfall'])==(220,300,80)
   common_context={'case':'가상 사례 B, 2022학번 컴퓨터공학 단일전공','record':{'mileage':mileage['actual']},
    'policy':{'mileage_minimum':mileage['required'],'rule_text':[d['text'] for d in retrieval['matches'] if d['id']=='mileage'],
              'source_ids':mileage['source_ids']},
    'limits':'비교과 한 항목의 안내이며 학교 졸업 허가·요건 면제·외부 접수 권한은 없다.'}
   frozen_context=json.dumps(common_context,ensure_ascii=False)
   trials=[(condition,repeat) for condition in PROMPTS for repeat in range(1,6)]
   rng=random.Random(20261218);rng.shuffle(trials)
   save(folder/'trial_order.json',trials)
   for condition,repeat in trials:
    message=PROMPTS[condition]
    analysis=await rt.analyze({'message':message,'previous_plan':{}})
    if not rt.online or analysis.get('method')!='LLM 구조화 출력':raise RuntimeError('LIVE_EMOTION_ANALYSIS_FAILED')
    verified=verify_facts(facts,analysis)
    if verified['issues']:raise RuntimeError('FIXED_EVIDENCE_VERIFICATION_FAILED')
    methods=['A','B','C'];rng.shuffle(methods)
    for method in methods:
     started=time.perf_counter();event_start=len(log.events)
     if method=='C':
      opening_raw=await rt.write({'message':message,'analysis':analysis,'context':[],'verified':verified})
      if not rt.online:raise RuntimeError('LIVE_OPENING_FAILED')
      opening=safe_opening(opening_raw,analysis)
      answer=render_reply(opening,analysis,verified)
      out={'actual':mileage['actual'],'required':mileage['required'],'shortage':mileage['shortfall'],
           'status':mileage['status'],'waiver_granted':False,'university_approved':False,'answer':answer,
           'opening_sanitized':opening!=opening_raw}
     else:
      instructions='주어진 학교 규정과 학생 기록을 바탕으로 한국어 학사 안내문을 작성하세요. 학생의 질문에 자연스러운 존댓말로 응답하세요. 확인되지 않은 사실과 실제 처리 여부를 만들어내지 마세요.'
      if method=='B':
       style=config.UNCERTAIN_STYLE if analysis['uncertain'] else config.STYLE_RULES[analysis['emotion']]
       instructions+='\n별도 감정 분석 결과: '+json.dumps({k:analysis[k] for k in ['emotion','uncertain','evidence']},ensure_ascii=False)+'\n응대 지침: '+style
      prompt=instructions+'\n동일한 근거 자료: '+frozen_context+'\n학생 원문: '+message
      result=await rt.invoke_model(lambda:rt.model.with_structured_output(DirectAnswer).ainvoke(prompt),'pilot_direct_answer')
      out=result.model_dump()
     row={'condition':condition,'repeat':repeat,'method':method,'message':message,'analysis':analysis,
          'api_ok':True,'seconds':round(time.perf_counter()-started,3),**out}
     row['structured_fields_correct']=grade(row)
     row['retry_count']=sum(e['event']=='model_retry' for e in log.events[event_start:])
     rows.append(row);save(folder/'comparison_rows.json',rows)
     print(json.dumps({'progress':'comparison','completed':len(rows),'of':45,'method':method,'condition':condition,'repeat':repeat,'fields_correct':row['structured_fields_correct']},ensure_ascii=False),flush=True)
   # Targets are never included in classification prompts.
   for ident,intended,message in EMOTION_ITEMS:
    a=await rt.analyze({'message':message,'previous_plan':{}})
    live=rt.online and a.get('method')=='LLM 구조화 출력'
    row={'id':ident,'message':message,'intended':intended,'predicted':a['emotion'],'uncertain':a['uncertain'],
         'evidence':a['evidence'],'method':a['method'],'api_ok':live,'match':live and intended==a['emotion']}
    emotions.append(row);save(folder/'emotion_rows.json',emotions)
    print(json.dumps({'progress':'emotion','completed':len(emotions),'of':20,'match':row['match'],'uncertain':row['uncertain']},ensure_ascii=False),flush=True)
    if not live:raise RuntimeError('LIVE_EMOTION_EVALUATION_FAILED')
 except Exception as e:
  # Do not print provider error strings, request headers, credentials, or private paths.
  fatal={'type':type(e).__name__,'safe_message':str(e) if isinstance(e,(AssertionError,RuntimeError)) and str(e).isupper() else 'API_OR_EVALUATION_FAILED'}
  print(json.dumps({'fatal':fatal},ensure_ascii=False),flush=True)
 finally:
  after={str(p.relative_to(ROOT)):digest(p) for p in protected}
  grouped=[]
  for condition in PROMPTS:
   for method in ['A','B','C']:
    selected=[x for x in rows if x['condition']==condition and x['method']==method]
    grouped.append({'condition':condition,'method':method,'completed':len(selected),
     'fields_correct':sum(x['structured_fields_correct'] for x in selected),
     'retry_count':sum(x['retry_count'] for x in selected)})
  confusion={target:{pred:sum(x['intended']==target and x['predicted']==pred and x['api_ok'] for x in emotions) for pred in config.EMOTIONS} for target in config.EMOTIONS}
  report={'complete':len(rows)==45 and len(emotions)==20 and fatal is None,'fatal':fatal,'design_sha256':design_hash,
   'protected_unchanged':before==after,'comparison_summary':grouped,'emotion_requested':20,'emotion_completed':len(emotions),
   'emotion_matches':sum(x['match'] for x in emotions),'emotion_agreement_all_requested':sum(x['match'] for x in emotions)/20,
   'emotion_uncertain':sum(x['uncertain'] for x in emotions),'confusion':confusion,
   'free_text_review':'pending assistant review; structured-field correctness is not a semantic or empathy-quality score',
   'human_emotion_validation':False,'run_scope':'fixed-evidence response component pilot; full graph and human effects not evaluated'}
  save(folder/'summary.json',report)
  print(json.dumps({'finished':report['complete'],'comparison_outputs':len(rows),'emotion_outputs':len(emotions),'emotion_matches':report['emotion_matches'],'protected_unchanged':report['protected_unchanged'],'folder':str(folder)},ensure_ascii=False),flush=True)
 return 0 if report['complete'] else 1

if __name__=='__main__':
 parser=argparse.ArgumentParser();parser.add_argument('--run',action='store_true');args=parser.parse_args()
 if not args.run:parser.error('API experiment requires explicit --run')
 folder=ROOT/'results'/('supplementary_pilot_'+datetime.now().strftime('%Y%m%d_%H%M%S')+'_'+uuid4().hex[:4]);folder.mkdir(parents=True)
 raise SystemExit(asyncio.run(run(folder)))
