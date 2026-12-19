import unittest
from types import SimpleNamespace
from demo_final import build_sequence,make_report

def fixture(case='B',include_anger=False):
    args=SimpleNamespace(case=case,include_anger=include_anger,offline=True,auto_approve=True)
    cases=[]
    for label,message,points in build_sequence(args):
        emotion={'neutral':'중립','anxious':'불안','angry':'분노','system_changed':'중립'}[label]
        mileage={'actual':points,'required':300,'shortfall':max(300-points,0),
                 'status':'충족'if points>=300 else'미충족'}
        cases.append({'case':label,'message':message,'emotion':emotion,'opening':emotion+' 안내',
                      'mileage':mileage,'academic_items':[{'id':'mileage',**mileage}],
                      'rag_ids':['mileage'],'issues':[],'mcp_called':True,'approval_status':'approved'})
    return args,cases

class EmotionDemoTests(unittest.TestCase):
    def test_b_four_steps_and_old_three_step_compatibility(self):
        for case,expected in [('B',['neutral','anxious','angry','system_changed']),
                              (None,['neutral','anxious','system_changed'])]:
            args,cases=fixture(case)
            report=make_report(cases,{},True,args)
            self.assertEqual(report['expected_labels'],expected)
            self.assertTrue(all(report['checks'].values()))

    def test_system_change_is_not_mistaken_for_angry_case(self):
        args,cases=fixture();cases[-1]['mileage']['actual']=220
        report=make_report(cases,{},True,args)
        self.assertFalse(report['checks']['같은 학생 시스템 220→300 실제 조회'])

    def test_fact_changes_when_angry_fail_the_evidence_checks(self):
        args,cases=fixture();angry=next(c for c in cases if c['case']=='angry')
        angry['mileage']['required']=0;angry['academic_items'][0]['required']=0
        report=make_report(cases,{},True,args)
        self.assertFalse(report['checks']['감정 변화에도 판정 동일'])
        self.assertFalse(report['checks']['분노에도 비교과 점수·기준·부족분 유지'])

    def test_missing_angry_or_duplicate_labels_do_not_pass(self):
        args,cases=fixture();missing=[c for c in cases if c['case']!='angry']
        report=make_report(missing,{},True,args)
        self.assertFalse(report['checks']['4개 흐름 완료'])
        cases[2]['case']='neutral'
        self.assertFalse(make_report(cases,{},True,args)['checks']['4개 흐름 완료'])

if __name__=='__main__':unittest.main()
