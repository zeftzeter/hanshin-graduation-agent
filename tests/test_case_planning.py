import copy
import unittest
from unittest.mock import patch
from case_profiles import load_case,PRIVATE_A
from domain import audit_student
from graduation_planning import graduation_month
from project import Runtime,Log,verify_facts,request_plan,render_reply,execute_turn
from types import SimpleNamespace

class PlanningTests(unittest.TestCase):
    def test_calendar_is_derived_from_current_term_not_admission_year(self):
        self.assertEqual(graduation_month({'year':2026,'semester':2},0),'2027-02')
        self.assertEqual(graduation_month({'year':2026,'semester':2},1),'2027-08')
        self.assertEqual(graduation_month({'year':2026,'semester':2},2),'2028-02')
        self.assertIsNone(graduation_month({'year':2026,'semester':3},0))
        self.assertIsNone(graduation_month({'year':2026,'semester':True},0))

    def test_missing_freshman_requirements_despite_projected_credit_total(self):
        result=audit_student(load_case('B'));plan=result['graduation_plan']
        self.assertEqual(plan['current_earned']['total'],118)
        self.assertEqual(plan['projected_if_all_pass']['total'],130)
        self.assertEqual(plan['additional_credits_lower_bound'],0)
        self.assertIn('대학생활길잡이 이수 과목 수',plan['blockers'])
        self.assertFalse(plan['is_degree_approval'])

    def test_synthetic_early_case_checks_gpa_and_semester_separately(self):
        result=audit_student(load_case('C'));plan=result['graduation_plan']
        self.assertTrue(plan['early']['numeric_conditions_met'])
        self.assertFalse(plan['early']['is_degree_approval'])
        self.assertGreater(result['unknown_count'],0)
        self.assertEqual(plan['credit_only_candidate_date'],'2027-02')

    def test_early_low_gpa_or_eighth_semester_not_eligible(self):
        for change in ({'early_gpa_all_attempts':4.19},{'early_gpa_all_attempts':999},{'registered_semesters':8}):
            s=load_case('C');s.update(change);plan=audit_student(s)['graduation_plan']
            self.assertFalse(plan['early']['numeric_conditions_met'])
            self.assertIsNone(plan['credit_only_candidate_date'])

    def test_bad_pending_or_current_totals_do_not_produce_dates(self):
        for field in ('credits','in_progress'):
            s=load_case('B');s[field]['total']=999
            p=audit_student(s)['graduation_plan']
            self.assertNotIn('credit_only_candidate_date',p)

    def test_transfer_scope_stays_blocked(self):
        s=load_case('C');s['entry_type']='편입'
        result=audit_student(s)
        self.assertEqual([i['id']for i in result['items']],['scope'])
        self.assertNotIn('graduation_plan',result)

    def test_target_year_not_interpreted_as_admission_year(self):
        p=request_plan('2027년 2월이 목표 졸업학기야. 확인해줘',load_case('B'))
        self.assertEqual(p['intent'],'planning');self.assertEqual(p['cohort'],2022)
        self.assertTrue(p['needs_system'])

    def test_missing_documents_hold_full_plan(self):
        s=load_case('B');a={'plan':{'needs_system':True,'intent':'planning'}}
        v=verify_facts({'student_id':s['student_id'],'audit':audit_student(s)},a)
        self.assertTrue(v['issues'])

    @unittest.skipUnless(PRIVATE_A.exists(),'실제 사례 A는 공개 소스에 포함되지 않는 로컬 입력')
    def test_local_real_case_keeps_original_credits_and_user_override_separate(self):
        s=load_case('A');original=copy.deepcopy(s);result=audit_student(s)
        self.assertFalse(result['fictional'])
        self.assertEqual(s,original)
        self.assertEqual(s['credits']['major'],s['record_original_totals']['major']+s['record_original_totals']['general_electives'])
        self.assertEqual(s['credits']['total'],s['record_original_totals']['total'])
        p=result['graduation_plan']
        self.assertEqual(p['projected_if_all_pass']['total'],s['credits']['total']+s['in_progress']['total'])
        self.assertGreater(p['projected_shortfalls']['total'],0)
        self.assertIn('사용자 지정',p['classification_note'])
        self.assertIn('등록학기 증빙 확인',p['blockers'])

class CaseRuntimeTests(unittest.IsolatedAsyncioTestCase):
    async def test_all_case_planning_queries_retrieve_actual_required_cards(self):
        for letter in ('B','C'):
            rt=Runtime.__new__(Runtime);rt.student=load_case(letter)
            p=request_plan('목표 졸업학기와 부족 항목 알려줘',rt.student)
            result=rt.retrieve(p,'local');audit=audit_student(rt.student)
            verified=verify_facts({'student_id':rt.student['student_id'],'audit':audit,'retrieval':result},{'plan':p})
            self.assertFalse(verified['issues'],(letter,verified['issues']))
            out=render_reply('확인한 항목부터 안내합니다.',{'plan':p},verified)
            self.assertIn('목표 졸업학기',out)
            if letter=='C':self.assertIn('조기졸업 사전 점검',out)

    async def test_invalid_approval_input_requires_explicit_retry(self):
        from project import create_runtime
        log=Log()
        async with create_runtime('student_001',log,offline=True)as(graph,rt):
            with patch('builtins.input',side_effect=['잘못입력','r'])as ask:
                out=await execute_turn(graph,rt,'내 비교과 알려줘',[],{},SimpleNamespace(decision='ask'),log)
            self.assertEqual(ask.call_count,2)
            self.assertEqual(out['status'],'rejected')
            resumes=[e for e in log.events if e['event']=='approval_resume']
            self.assertEqual([e['decision']for e in resumes],['reject'])

if __name__=='__main__':unittest.main()
