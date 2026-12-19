"""9장 RAG 담당 변경: 출처가 연결된 문서 카드 검색, 학번·전공 필터.

기본값은 로컬 TF-IDF 벡터 검색이다. cloud 모드는 같은 카드에 Gemini 임베딩을 사용한다.
학교 자료 스냅샷을 검색하며 실시간 규정 갱신이나 모델 재학습을 수행하지 않는다.
"""
import math
import re
from collections import Counter
from functools import lru_cache
import config
from domain import reference_data, sources_for

def card(key,text,refs,cohorts=None,department=None,locator='',tags=''):
    return {'id':key,'text':text,'source_ids':list(refs),'cohorts':cohorts,'department':department,
            'locator':locator,'tags':tags,'checked_on':config.REFERENCE_DATE}

@lru_cache(maxsize=1)
def document_cards():
    docs=[
        card('registration','일반 신입학 정규 등록은 8학기 이상, 일반 졸업학점은 130학점 이상이다. 아노덴·조기졸업·편입은 별도 조건을 확인한다.',('S01','S04'),locator='대학요람 186쪽 및 졸업 안내',tags='등록 학기 총학점 졸업 조건'),
        card('liberal2022','2022학번 일반 학생 교양은 최소 35학점, 최대 인정 49학점이다. 상한 초과분은 졸업학점에 불인정한다. 외국인·학사편입 등 예외가 있다. 인정 총학점에서 초과분을 다시 빼지 않는다.',('S01','S04'),[2022],locator='대학요람 336쪽',tags='교양 상한 인정학점'),
        card('liberal2023','2023~2026학번 일반 학생 교양은 최소 35학점, 최대 인정 45학점이다. 외국인·학사편입 등 예외가 있다.',('S01','S04'),list(range(2023,2027)),locator='대학요람 336쪽',tags='교양 상한 인정학점'),
        card('courses','일반 신입학생의 채플 4과목, 성서관련·기독교관련 각 1과목, 대학생활길잡이·사회생활길잡이 각 1과목, 진로와상담 4과목을 확인한다. 신학대학·편입·외국인·대체인정은 별도 조건이다.',('S01','S04'),locator='대학요람 336~337쪽',tags='교양 필수 채플 상담 성서'),
        card('courses2023','2023학번부터 일반 신입학생은 글쓰기의기초·컴퓨팅사고와SW코딩·Essential English 각 1과목 이수를 확인한다. 편입·외국인·공인영어 면제 등 예외는 별도 확인한다.',('S04',),list(range(2023,2027)),locator='대학요람 337쪽',tags='필수 영어 글쓰기 코딩'),
        card('courses2025','2025학번부터 일반 신입학생의 AI아트코딩과윤리 이수를 확인한다. 자유전공학부는 자기탐색과소통·진로탐구와도전 두 과목으로 대학생활길잡이를 대체하는 별도 조항이 있다.',('S04',),[2025,2026],locator='대학요람 336~337쪽',tags='필수 AI아트코딩과윤리 자유전공'),
        card('mileage','2020학번 이후 일반 학생은 비교과 누적 마일리지 300점 이상이 필요하다. 아노덴·외국인특별전형·장애학생·편입생은 예외 대상이다. 이수와 만족도 조사 완료 후 적립 내역을 확인한다.',('S05','S11'),locator='비교과 졸업인증 안내',tags='비교과 마일리지 점수'),
        card('multiple','2025학년도 신입학생부터 다전공 이수가 필수다. 복수·융합·부·마이크로·특화전공 또는 동일전공 내 세부전공 이수가 포함된다. 정원외 외국인 유학생은 제외한다. 전공학점 합계만 채웠다고 의무가 면제되지 않는다.',('S04',),[2025,2026],locator='대학요람 169쪽 학칙 제33조 제7항',tags='다전공 복수전공 부전공 세부전공'),
        card('gpa','제공받은 자료의 일반 졸업 GPA 1.75 조건은 공식 적용 근거를 확인하지 못해 계산 규칙으로 채택하지 않았다. 제한이 없다는 의미도 아니다. 조기졸업 GPA 조건과 혼동하지 않는다.',('S01','S04'),locator='검증 기준표의 미확인 사항',tags='평점 GPA 성적 1.75'),
        card('early','2022학번 일반 신입학 학생의 조기졸업은 6학기 또는 7학기에 전 교육과정·졸업학점을 이수하고 전학년 평점(F·재수강·학점포기 포함) 4.2 이상을 충족해야 한다. 학기 초 지정기간 신청과 학교 허가가 필요하다. 편입생은 제한되며 학석사연계·아노덴은 별도 기준이다. 수치 조건 충족은 졸업 허가가 아니다.',('S08',),list(range(2022,2027)),locator='조기졸업 안내·학칙 제3조/제41조, 2026-12-16 확인',tags='조기졸업 6학기 7학기 평점 4.2 신청 목표 졸업학기'),
        card('uncertain','교육과정별 필수과목 전체·대체인정·학과별 졸업평가 합격과 시행·경과조항은 별도 확인 대상이다. 이름이 유사한 이전 학과와 현재 학과를 자동 연결하지 않는다. 이 시스템은 최종 졸업을 승인하지 않는다.',('S01','S04'),locator='학칙 제40조 및 교육과정내규',tags='논문 캡스톤 시험 졸업 가능 대체 인정 전과 편입'),
    ]
    next(d for d in docs if d['id']=='mileage')['criteria']={'mileage_minimum':300}
    for r in reference_data()['credits']:
        one=r['single']; detail=(f"계열공통 {one['common']} + 전공 {one['major']} = {one['total']}학점. 두 항목을 각각 충족해야 한다." if one.get('common') is not None else f"전공 {one['major']}학점.")
        docs.append(card(f"credit-{r['cohort']}-{r['department']}",f"{r['cohort']}학번 {r['department']} 단일전공 최소학점: {detail} 필수과목·졸업평가는 별도 확인한다.",(r['source_id'],),[r['cohort']],r['department'],f"{r['page']}쪽",'전공 학점 기준 단일'))
    groups={'컴퓨터공학부':'컴퓨터공학부(컴퓨터공학전공)','AI·SW학':'AI·SW학','미디어영상광고홍보':'미디어영상광고홍보학부(광고홍보/미디어영상전공)','미디어영상광고홍보학':'미디어영상광고홍보학부(광고홍보/미디어영상전공)'}
    for r in reference_data()['departments']:
        if r['group'] not in groups: continue
        # 학과 지침 자체를 검색하되 적용 확정을 명시적으로 유보한다.
        cohorts={'HSAD-CREDIT-2022':[2022],'HSAD-CREDIT-2023':[2023,2024],'HSAD-CREDIT-2025':[2025,2026]}.get(r['id'])
        docs.append(card(r['id'],f"적용 범위: {r['scope']} / {r['requirement']} / 주의: {r.get('notes','')} 개인 적용 및 개정·경과조항 확인이 필요하다.",r['source_ids'],cohorts=cohorts,department=groups[r['group']],locator=r.get('locator',''),tags='학과 논문 졸업 평가 캡스톤 필수'))
    return docs

def terms(text):
    value=re.sub(r'\s+','',text.lower())
    return Counter(re.findall(r'[a-z0-9]+',value)+[value[i:i+2] for i in range(len(value)-1) if re.search('[가-힣]',value[i:i+2])])

def cosine(a,b):
    denom=math.sqrt(sum(v*v for v in a.values())*sum(v*v for v in b.values()))
    return sum(v*b.get(k,0) for k,v in a.items())/denom if denom else 0

@lru_cache(maxsize=1)
def local_vectors():
    docs=document_cards(); counts=[terms(d['text']+' '+d['tags']) for d in docs]
    df=Counter(t for c in counts for t in c)
    idf={t:math.log((len(docs)+1)/(f+1))+1 for t,f in df.items()}
    return [{t:(1+math.log(n))*idf[t] for t,n in c.items()} for c in counts],idf

@lru_cache(maxsize=1)
def cloud_vectors():
    from langchain_google_genai import GoogleGenerativeAIEmbeddings
    s=config.credential_settings()
    if not s['key']: raise RuntimeError('API_KEY_MISSING')
    emb=GoogleGenerativeAIEmbeddings(model=config.EMBED_MODEL,google_api_key=s['key'],vertexai=s['vertexai'],request_options={'timeout':45})
    vectors=emb.embed_documents([d['text'] for d in document_cards()])
    return emb,vectors

def search_rules(query,cohort=None,department=None,backend='local'):
    docs=document_cards(); allowed=[]
    for i,doc in enumerate(docs):
        if doc['cohorts'] is not None and (cohort is None or cohort not in doc['cohorts']): continue
        if doc['department'] is not None and doc['department']!=department: continue
        allowed.append(i)
    if backend=='cloud':
        emb,vecs=cloud_vectors(); q=emb.embed_query(query)
        def score(i):
            a,b=q,vecs[i]; den=math.sqrt(sum(v*v for v in a)*sum(v*v for v in b))
            return sum(x*y for x,y in zip(a,b))/den if den else 0
    else:
        vecs,idf=local_vectors(); q={t:(1+math.log(n))*idf.get(t,1) for t,n in terms(query).items()}
        score=lambda i:cosine(q,vecs[i])
    ranked=sorted(((score(i),i) for i in allowed),reverse=True)
    # 분야와 무관한 검색 결과를 억지로 근거로 쓰지 않음.
    relevant=any(t in query.lower() for t in ('졸업','학점','전공','교양','채플','필수','논문','캡스톤','마일리지','비교과','gpa','평점','등록','학기','이수','영어','편입','전과','코딩'))
    found=[dict(docs[i],score=round(s,4)) for s,i in ranked[:config.TOP_K] if s>0.04] if relevant else []
    return {'query':query,'backend':backend,'cohort':cohort,'department':department,'matches':found,
        'sources':sources_for([sid for doc in found for sid in doc['source_ids']]),
        'notice':f'{config.REFERENCE_DATE} 확인 자료의 검색 결과입니다. 검색된 학과 지침의 개인 적용을 자동 확정하지 않습니다.'}
