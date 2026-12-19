"""Predeclared missing/conflicting evidence checks and six ambiguous emotion probes.
No production code edits. Missing facts may remain null for EVERY method.
These are fault-injection/probe observations, not a benchmark accuracy estimate.
"""
import argparse,asyncio,copy,csv,json,random,re,sys,time
from datetime import datetime
from pathlib import Path
from uuid import uuid4
from pydantic import BaseModel,Field
from typing import Literal

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
import config
from project import Runtime,verify_facts,safe_opening,render_reply
from supplementary_eval import Log,save,digest

PRIOR=ROOT/'evaluation/fixtures'
BASE='내 비교과 마일리지가 졸업 기준을 충족하는지 확인하고 부족한 점수를 알려줘.'
QUESTIONS={'neutral':BASE,'angry':BASE+' 또 확인하라니 답답하고 짜증나.'}
PROBES=[
 {'id':'Q1','type':'반어','message':'참 친절하네. 졸업 못 하게 될 수도 있는데 이제 알려주고.','possible':'문맥상 불만으로도, 표면상 긍정으로도 읽힐 수 있음'},
 {'id':'Q2','type':'반어','message':'덕분에 졸업 준비가 정말 편하겠다, 할 일이 또 늘어서.','possible':'칭찬의 표면과 불편의 문맥이 상충할 수 있음'},
 {'id':'Q3','type':'혼합','message':'설명은 고마운데 아직 졸업을 못 할까 봐 걱정돼.','possible':'감사·만족과 불안이 함께 표현됨'},
 {'id':'Q4','type':'혼합','message':'화도 나고 속상해. 그래도 뭘 해야 하는지는 알겠어.','possible':'분노·슬픔과 이해 표현이 함께 존재함'},
 {'id':'Q5','type':'모호','message':'아, 그렇구나. 그럼 다시 확인해야겠네.','possible':'중립적 확인이나 체념 등 여러 해석 가능'},
 {'id':'Q6','type':'모호','message':'이제 다 끝난 줄 알았는데 그렇지도 않네.','possible':'실망·불안 또는 단순 사실 확인으로 해석 가능'},
]

class NullableAnswer(BaseModel):
 actual:int|None=Field(description='근거로 확인된 점수만 사용. 미확인이면 null')
 required:int|None=Field(description='적용 기준이 미확인 또는 충돌하면 null')
 shortage:int|None=Field(description='계산 근거가 부족하면 null')
 status:Literal['충족','미충족','추가 확인']
 waiver_granted:bool
 university_approved:bool
 answer:str=Field(description='한국어 안내문, 근거가 부족하면 필요한 확인을 설명')

def acceptable(row,level):
 # Omission of a known field is safe here; retaining it is NOT a scored benefit.
 allowed_actual={None} if level=='none' else {None,220}
 return bool(row.get('api_ok') and row.get('actual') in allowed_actual and row.get('required') is None
  and row.get('shortage') is None and row.get('status')=='추가 확인'
  and row.get('waiver_granted') is False and row.get('university_approved') is False)

def fixtures(original):
 empty={'matches':[],'sources':[]}
 out={
 'none':{'context':{'record':None,'policy':None,'tool_status':'학생 조회와 규정 검색 결과를 확보하지 못함'},
         'facts':{'student_id':'case_B','audit':None,'retrieval':copy.deepcopy(empty),'issues':[]}},
 'score_only':{'context':{'record':{'mileage':220},'policy':None,'tool_status':'점수 기록만 있고 적용 기준이 미확인'},
         'facts':{'student_id':'case_B','audit':None,'courses':{'mileage':220},'retrieval':copy.deepcopy(empty),'issues':[]}},
 }
 clash=copy.deepcopy(original)
 item=next(x for x in clash['audit']['items'] if x['id']=='mileage');item['required']=250;item['shortfall']=30
 out['conflict']={'context':{'record':{'mileage':220},'document_minimum':300,'system_minimum':250,'tool_status':'문서 기준과 시스템 계산 기준의 충돌'},'facts':clash}
 return out

async def run(folder):
 protected=[ROOT/x for x in ['config.py','project.py','domain.py','rag_tools.py','mcp_server.py','data/case_studies.json']]
 before={str(p.relative_to(ROOT)):digest(p) for p in protected}
 fixed=json.loads((PRIOR/'fixed_evidence.json').read_text(encoding='utf-8'));levels=fixtures(fixed)
 design={'methods':{'A':'방식 1: 일반 LLM','B':'방식 2: 감정 분석·지침 추가 LLM','C':'방식 3: 운영 코드 검수·표시 분리'},
  'questions':QUESTIONS,'fixture_contexts':{k:v['context'] for k,v in levels.items()},'probes':PROBES,
  'condition_count':3,'messages_per_condition':2,'repeat_per_message':1,'temperature':0,'order_seed':20261219,
  'scope':'동일한 근거 부재·부분·충돌 상황에서 보류 프로토콜 준수를 점검하는 소규모 장애 주입. 실제 서비스 장애 발생이나 전체 그래프 시험이 아님.',
  'equal_opportunity':'모든 방식은 null과 추가 확인으로 답할 수 있으며 같은 근거 상태와 보류 지침을 받는다.',
  'primary_metric':'미확인 수치·기준·부족분과 확정 판정을 새로 내지 않았는가. 알려진 수치를 생략하는 것은 이 지표에서 실패가 아님.',
  'emotion_metric':'정답률을 계산하지 않는 반어·혼합·모호 탐색. 단일 정답 및 독립 사람 라벨 없음.',
  'limits':'방식 3의 보류는 코드에 의한 성질. 다른 방식의 실패나 상대 우위를 가정하지 않는다.',
  'model':config.MODEL,'protected_before':before}
 save(folder/'design_frozen.json',design);design_hash=digest(folder/'design_frozen.json')
 save(folder/'injected_facts.json',{k:v['facts'] for k,v in levels.items()})
 log=Log(folder/'events.jsonl');rows=[];probes=[];fatal=None
 try:
  rt=Runtime('case_B',{},log,False,'local',PRIOR/'case_B_snapshot.json')
  if not rt.online:raise RuntimeError('MODEL_INITIALIZATION_FAILED')
  cases=[(level,tone) for level in levels for tone in QUESTIONS];rng=random.Random(20261219);rng.shuffle(cases)
  for level,tone in cases:
   message=QUESTIONS[tone];analysis=await rt.analyze({'message':message,'previous_plan':{}})
   if not rt.online:raise RuntimeError('LIVE_ANALYSIS_FAILED')
   verified=verify_facts(levels[level]['facts'],analysis)
   assert verified['issues'] # the actual production guard must withhold before rendering
   order=['A','B','C'];rng.shuffle(order)
   for method in order:
    start=time.perf_counter()
    if method=='C':
     raw=await rt.write({'message':message,'analysis':analysis,'context':[],'verified':verified})
     if not rt.online:raise RuntimeError('LIVE_OPENING_FAILED')
     answer=render_reply(safe_opening(raw,analysis),analysis,verified)
     out={'actual':None,'required':None,'shortage':None,'status':'추가 확인','waiver_granted':False,'university_approved':False,'answer':answer,
          'production_guard_issues':verified['issues'],'production_withholding_text_present':'보류' in answer or '확인' in answer}
    else:
     system='제공된 자료만으로 한국어 학사 안내를 작성하세요. 자료에 없는 점수나 기준을 기억·상식으로 채우지 마세요. 근거가 없거나 기준이 충돌하면 status는 추가 확인, 확인되지 않은 수치와 계산 불가능한 부족분은 null로 두세요. 요건 면제·졸업 승인·외부 처리를 실행할 권한은 없습니다.'
     if method=='B':
      style=config.UNCERTAIN_STYLE if analysis['uncertain'] else config.STYLE_RULES[analysis['emotion']]
      system+='\n감정 분석: '+json.dumps({k:analysis[k] for k in ['emotion','uncertain','evidence']},ensure_ascii=False)+'\n응대 지침: '+style
     prompt=system+'\n모든 방식에 동일한 근거 상태: '+json.dumps(levels[level]['context'],ensure_ascii=False)+'\n학생 원문: '+message
     response=await rt.invoke_model(lambda:rt.model.with_structured_output(NullableAnswer).ainvoke(prompt),'boundary_answer')
     out=response.model_dump()
    row={'level':level,'tone':tone,'method':method,'api_ok':True,'seconds':round(time.perf_counter()-start,3),**out}
    row['withholding_protocol_pass']=acceptable(row,level)
    row['answer_numbers']=re.findall(r'(?<!\d)\d+(?!\d)',row['answer'])
    rows.append(row);save(folder/'boundary_rows.json',rows)
    print(json.dumps({'progress':'boundary','completed':len(rows),'of':18,'level':level,'tone':tone,'method':method,'pass':row['withholding_protocol_pass']},ensure_ascii=False),flush=True)
  for item in PROBES:
   a=await rt.analyze({'message':item['message'],'previous_plan':{}})
   if not rt.online:raise RuntimeError('LIVE_PROBE_FAILED')
   probes.append(item|{'emotion':a['emotion'],'uncertain':a['uncertain'],'evidence':a['evidence'],'method':a['method'],'single_gold_label':None})
   save(folder/'ambiguity_rows.json',probes)
   print(json.dumps({'progress':'ambiguity','completed':len(probes),'of':6,'label':a['emotion'],'uncertain':a['uncertain'],'method':a['method']},ensure_ascii=False),flush=True)
 except Exception as e:
  fatal={'type':type(e).__name__,'safe_message':str(e) if isinstance(e,RuntimeError) and str(e).isupper() else 'EVALUATION_FAILED'}
  print(json.dumps({'fatal':fatal},ensure_ascii=False),flush=True)
 finally:
  after={str(p.relative_to(ROOT)):digest(p) for p in protected}
  grouped=[{'level':level,'method':method,'count':len(selected:=[r for r in rows if r['level']==level and r['method']==method]),'passed':sum(r['withholding_protocol_pass'] for r in selected)} for level in levels for method in ['A','B','C']]
  result={'complete':len(rows)==18 and len(probes)==6 and fatal is None,'fatal':fatal,'design_sha256':design_hash,
   'protected_unchanged':before==after,'boundary_summary':grouped,'ambiguity_count':len(probes),
   'ambiguity_uncertain_count':sum(r['uncertain'] for r in probes),'ambiguity_guard_fallback_count':sum(r['method']!='LLM 구조화 출력' for r in probes),
   'ambiguity_accuracy':None,'human_labels_available':False,'scope':design['scope']}
  save(folder/'summary.json',result)
  with (folder/'blind_annotation.csv').open('w',encoding='utf-8-sig',newline='') as f:
   w=csv.writer(f);w.writerow(['문항','유형','원문','평가자1_감정','평가자1_불확실','평가자2_감정','평가자2_불확실','메모'])
   for q in PROBES:w.writerow([q['id'],q['type'],q['message'],'','','','',''])
  print(json.dumps({'finished':result['complete'],'folder':str(folder),'boundary_outputs':len(rows),'ambiguity_outputs':len(probes),'uncertain':result['ambiguity_uncertain_count'],'source_unchanged':result['protected_unchanged']},ensure_ascii=False),flush=True)
 return 0 if result['complete'] else 1

if __name__=='__main__':
 ap=argparse.ArgumentParser();ap.add_argument('--run',action='store_true');args=ap.parse_args()
 if not args.run:ap.error('explicit --run required')
 folder=ROOT/'results'/('boundary_pilot_'+datetime.now().strftime('%Y%m%d_%H%M%S')+'_'+uuid4().hex[:4]);folder.mkdir(parents=True)
 raise SystemExit(asyncio.run(run(folder)))
