import unittest
import copy
from domain import get_student,audit_student,find_credit_rule,FAIL,UNKNOWN,PASS
from rag_tools import search_rules
from project import request_plan,safe_opening,verify_facts

def by_id(report,key): return next(r for r in report['items'] if r['id']==key)

class DomainTests(unittest.TestCase):
    def test_missing_credits_and_mileage(self):
        r=audit_student(get_student('student_001'))
        self.assertEqual(by_id(r,'major')['shortfall'],6)
        self.assertEqual(by_id(r,'total')['shortfall'],6)
        self.assertEqual(by_id(r,'mileage')['shortfall'],80)

    def test_numbers_met_is_not_degree_approval(self):
        r=audit_student(get_student('student_002'))
        self.assertEqual(r['unmet_count'],0)
        self.assertGreater(r['unknown_count'],0)
        self.assertEqual(r['status'],UNKNOWN)

    def test_components_not_interchangeable(self):
        r=audit_student(get_student('student_003'))
        self.assertEqual(by_id(r,'common')['shortfall'],6)
        self.assertEqual(by_id(r,'major')['status'],PASS)

    def test_cohort_distinction(self):
        self.assertEqual(find_credit_rule(2022,'컴퓨터공학부(컴퓨터공학전공)')['single']['major'],72)
        self.assertEqual(find_credit_rule(2024,'AI·SW학')['single']['common'],36)
        self.assertIsNone(find_credit_rule(2022,'AI·SW학'))

    def test_raw_credit_cap_once(self):
        s=get_student('student_005'); r=audit_student(s)
        self.assertEqual(by_id(r,'total')['actual'],129)
        self.assertEqual(by_id(r,'total')['shortfall'],1)
        s['credits'].update(basis='official_recognized',total=129,liberal=49)
        self.assertEqual(by_id(audit_student(s),'total')['actual'],129)

    def test_uncertain_credit_basis_and_bad_sum(self):
        for change in ({'basis':'unknown'},{'total':999},{'major':None},{'total':-1}):
            s=get_student('student_001'); s['credits'].update(change)
            self.assertEqual(by_id(audit_student(s),'total')['status'],UNKNOWN)

    def test_unknown_values_are_not_zero(self):
        s=get_student('student_001'); s['completed_requirements']['채플']=None
        self.assertEqual(by_id(audit_student(s),'course:채플')['status'],UNKNOWN)

    def test_2025_obligation_and_course(self):
        r=audit_student(get_student('student_004'))
        self.assertEqual(by_id(r,'multiple')['status'],FAIL)
        self.assertEqual(by_id(r,'course:AI아트코딩과윤리')['shortfall'],1)

    def test_special_and_future_scope_blocked(self):
        for changes in ({'entry_type':'편입'},{'changed_major':True},{'cohort':2027},{'major_type':'복수'},{'rule_conflict':True},{'curriculum_cohort':2021},{'graduation_term_confirmed':False},{'nationality_type':'외국인'}):
            s=get_student('student_001'); s.update(changes); r=audit_student(s)
            self.assertEqual(len(r['items']),1)
            self.assertEqual(r['items'][0]['status'],UNKNOWN)

    def test_not_found(self):
        self.assertIn('error',audit_student(None))

    def test_source_ids_resolve(self):
        for sid in [f'student_{i:03d}' for i in range(1,6)]:
            r=audit_student(get_student(sid)); sources={s['id'] for s in r['sources']}
            self.assertTrue(all(src in sources for item in r['items'] for src in item['source_ids']))

class RetrievalTests(unittest.TestCase):
    def test_year_and_department_filter(self):
        r=search_rules('컴퓨터공학 전공 학점',2022,'컴퓨터공학부(컴퓨터공학전공)')
        self.assertTrue(any('72' in d['text'] for d in r['matches']))
        self.assertFalse(any(d['department']=='AI·SW학' for d in r['matches']))
        r=search_rules('AI SW 전공 학점',2024,'AI·SW학')
        self.assertTrue(any(d['id'].startswith('credit-2024') for d in r['matches']))

    def test_outside_domain(self):
        self.assertEqual(search_rules('오늘 점심 메뉴',2022,'컴퓨터공학부(컴퓨터공학전공)')['matches'],[])

    def test_conversation_followup(self):
        p=request_plan('그럼 그거 얼마나 더 필요해?',get_student('student_001'),'mileage')
        self.assertTrue(p['needs_system'])
        self.assertEqual(p['intent'],'mileage')
        p=request_plan('그 기준 다시 알려줘',get_student('student_001'),'credits')
        self.assertEqual(p['intent'],'credits')
        self.assertIn('학점',p['query'])

    def test_general_followup_keeps_other_cohort(self):
        first=request_plan('2024학번 AI·SW학 전공 학점은?',get_student('student_001'))
        second=request_plan('그 기준 다시 알려줘',get_student('student_001'),first)
        self.assertEqual(second['cohort'],2024)
        self.assertEqual(second['department'],'AI·SW학')
        self.assertFalse(second['personal'])

    def test_specific_shortage_keeps_topic(self):
        p=request_plan('내 비교과는 얼마나 부족해?',get_student('student_001'))
        self.assertEqual(p['intent'],'mileage')
        p=request_plan('내 전공 학점 얼마나 부족해?',get_student('student_001'))
        self.assertEqual(p['intent'],'credits')

    def test_unseen_explicit_year_not_current_cohort(self):
        p=request_plan('2027학번 AI·SW학 전공 학점은?',get_student('student_001'))
        self.assertEqual(p['cohort'],2027)
        self.assertFalse(p['personal'])

    def test_hallucinated_opening_blocked(self):
        a={'emotion':'중립','uncertain':False}
        self.assertNotIn('졸업 확정',safe_opening('졸업 확정입니다.',a))
        self.assertNotIn('130',safe_opening('130학점이면 됩니다.',a))

    def test_wrong_student_audit_blocked(self):
        a={'plan':{'needs_system':True}}
        v=verify_facts({'student_id':'student_001','audit':audit_student(get_student('student_002'))},a)
        self.assertIsNone(v['audit']); self.assertTrue(v['issues'])

    def test_rag_system_mileage_conflict_holds(self):
        audit=audit_student(get_student('student_001'))
        retrieval=copy.deepcopy(search_rules('내 비교과 마일리지',2022,'컴퓨터공학부(컴퓨터공학전공)'))
        a={'plan':{'needs_system':True,'intent':'mileage'}}
        facts={'student_id':'student_001','audit':audit,'retrieval':retrieval}
        self.assertFalse(verify_facts(facts,a)['issues'])
        rule=next(d for d in retrieval['matches'] if d['id']=='mileage')
        rule['criteria']['mileage_minimum']=999
        self.assertTrue(verify_facts(facts,a)['issues'])

    def test_missing_rag_mileage_holds(self):
        audit=audit_student(get_student('student_001'))
        a={'plan':{'needs_system':True,'intent':'mileage'}}
        self.assertTrue(verify_facts({'student_id':'student_001','audit':audit},a)['issues'])

if __name__=='__main__': unittest.main()
