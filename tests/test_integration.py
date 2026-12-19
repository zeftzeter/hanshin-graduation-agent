import unittest
import json
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
from langgraph.types import Command
from project import create_runtime,Log,unpack
import config
from demo_final import update_mileage,save_json

class IntegrationTests(unittest.IsolatedAsyncioTestCase):
    async def test_same_mcp_session_reads_updated_demo_data(self):
        original=config.DATA/'students.json'; digest=hashlib.sha256(original.read_bytes()).hexdigest()
        with TemporaryDirectory(dir=config.ROOT/'results') as folder:
            demo=Path(folder)/'students_demo.json'
            save_json(demo,json.loads(original.read_text(encoding='utf-8')))
            update_mileage(demo,220)
            async with create_runtime('student_001',Log(),offline=True,student_file=demo) as (graph,rt):
                first=await rt.call('check_requirements')
                update_mileage(demo,300)
                second=await rt.call('check_requirements')
                old=next(r for r in first['items'] if r['id']=='mileage')
                new=next(r for r in second['items'] if r['id']=='mileage')
                self.assertEqual((old['actual'],old['status'],old['shortfall']),(220,'미충족',80))
                self.assertEqual((new['actual'],new['status'],new['shortfall']),(300,'충족',0))
                denied=unpack(await rt.tools['get_student_profile'].ainvoke({'student_id':'student_002'}))
                self.assertIn('error',denied)
        self.assertEqual(digest,hashlib.sha256(original.read_bytes()).hexdigest())

    async def test_real_mcp_binding_and_graph_interrupt(self):
        log=Log()
        async with create_runtime('student_001',log,offline=True) as (graph,rt):
            denied=unpack(await rt.tools['get_student_profile'].ainvoke({'student_id':'student_002'}))
            self.assertIn('error',denied)
            cfg={'configurable':{'thread_id':'test-reject'}}
            out=await graph.ainvoke({'message':'내 졸업요건 점검해줘. 불안해요.','student_id':'student_001'},cfg)
            self.assertIn('__interrupt__',out)
            self.assertIn('부족 6',out['reply'])
            self.assertIn('추가 확인',out['reply'])
            out=await graph.ainvoke(Command(resume='reject'),cfg)
            self.assertEqual(out['status'],'rejected')
            cfg={'configurable':{'thread_id':'test-approve'}}
            out=await graph.ainvoke({'message':'내 비교과 마일리지 알려줘','student_id':'student_001'},cfg)
            self.assertIn('부족 80',out['reply'])
            out=await graph.ainvoke(Command(resume='approve'),cfg)
            self.assertEqual(out['status'],'approved')

    async def test_emotion_does_not_change_audit(self):
        log=Log(); results=[]
        async with create_runtime('student_003',log,offline=True) as (graph,rt):
            for i,message in enumerate(['내 졸업요건 점검해줘','내 졸업요건 점검해줘. 불안해요.','내 졸업요건 점검해줘. 짜증나고 화나요.']):
                cfg={'configurable':{'thread_id':str(i)}}
                out=await graph.ainvoke({'message':message,'student_id':'student_003'},cfg)
                results.append(out['verified']['audit'])
            self.assertEqual(results[0],results[1]); self.assertEqual(results[1],results[2])

if __name__=='__main__': unittest.main()
