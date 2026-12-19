import unittest
from unittest.mock import patch
from project import Runtime,Log
from domain import get_student,audit_student,UNKNOWN

class FailureTests(unittest.IsolatedAsyncioTestCase):
    async def test_model_failure_uses_labeled_rules(self):
        with patch('config.create_model',side_effect=RuntimeError('FAKE_MODEL_FAILURE')):
            rt=Runtime('student_001',{},Log())
        self.assertFalse(rt.online)
        a=await rt.analyze({'message':'졸업 때문에 불안해요. 내 졸업요건 점검해줘.'})
        self.assertEqual(a['emotion'],'불안')
        self.assertIn('모델 추정 아님',a['method'])

    async def test_mcp_failure_holds_personal_audit(self):
        rt=Runtime('student_001',{},Log(),offline=True)
        a=await rt.analyze({'message':'내 졸업요건 점검해줘'})
        facts=await rt.investigate({'message':'내 졸업요건 점검해줘','analysis':a})
        self.assertTrue(facts['issues'])
        self.assertNotIn('audit',facts)

    async def test_conflicting_personal_cohort_holds(self):
        rt=Runtime('student_001',{},Log(),offline=True)
        a=await rt.analyze({'message':'나는 2024학번 AI·SW학인데 내 졸업요건 점검해줘'})
        facts=await rt.investigate({'analysis':a})
        self.assertTrue(facts['issues'])

    async def test_impossible_raw_deduction_is_unknown(self):
        s=get_student('student_005'); s['credits']['other_excluded']=999
        r=audit_student(s)
        self.assertEqual(next(row for row in r['items'] if row['id']=='total')['status'],UNKNOWN)

if __name__=='__main__': unittest.main()
