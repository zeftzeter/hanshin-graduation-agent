"""실제 로컬 MCP + LangGraph 5명 종단 검증. 모델 호출은 하지 않는다."""
import asyncio
import json
from langgraph.types import Command
import config
from project import Log,create_runtime

async def main():
    summaries=[]; transcripts=[]
    expected={'student_001':('total',6),'student_002':('total',0),'student_003':('common',6),'student_004':('multiple',None),'student_005':('total',1)}
    for sid,(key,shortage) in expected.items():
        log=Log()
        async with create_runtime(sid,log,offline=True) as (g,rt):
            cfg={'configurable':{'thread_id':sid}}
            out=await g.ainvoke({'message':'내 졸업요건 전체 점검해줘','student_id':sid},cfg)
            assert '__interrupt__' in out
            audit=out['verified']['audit']; row=next(r for r in audit['items'] if r['id']==key)
            assert row['shortfall']==shortage
            assert audit['unknown_count']>0
            assert out['verified']['issues']==[]
            out=await g.ainvoke(Command(resume='approve'),cfg)
            assert out['status']=='approved'
            summaries.append({'student_id':sid,'status':audit['status'],'unmet_count':audit['unmet_count'],'unknown_count':audit['unknown_count'],'mode':'offline_rules_real_mcp','result':'PASS'})
            transcripts.append(out['reply'])
    p=config.ROOT/'results'
    (p/'scenario_summary.json').write_text(json.dumps(summaries,ensure_ascii=False,indent=2),encoding='utf-8')
    (p/'가상학생_5명_실행결과.txt').write_text('\n\n'+'\n\n'+'\n\n'.join(transcripts),encoding='utf-8')
    print(json.dumps(summaries,ensure_ascii=False,indent=2))

if __name__=='__main__': asyncio.run(main())
