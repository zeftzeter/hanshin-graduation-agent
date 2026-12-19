import unittest
from types import SimpleNamespace
from unittest.mock import patch,Mock,AsyncMock
from case_profiles import load_case,session_file
from conversation_support import conversation_intent,handoff_packet,course_names
from demo_conversation import build_dialogue,make_report,summarize_turn
from domain import audit_student
from project import create_runtime,execute_turn,Log,request_plan,safe_opening,unpack,Runtime,model_error_details
from rag_tools import document_cards

class ConversationUnitTests(unittest.TestCase):
    def test_media_case_has_own_rules_and_missing_courses(self):
        audit=audit_student(load_case('D'))
        self.assertEqual(next(r for r in audit['items']if r['id']=='major')['required'],60)
        self.assertEqual(course_names(audit),['채플','기독교관련','진로와상담'])
        docs=[d for d in document_cards()if d['id'].startswith('HSAD-')]
        self.assertTrue(docs)
        self.assertEqual(next(d for d in docs if d['id']=='HSAD-CREDIT-2023')['cohorts'],[2023,2024])

    def test_natural_followups_and_no_honorific_student_messages(self):
        for letter in ['B','D']:
            s=load_case(letter);previous={}
            for i,m in enumerate(build_dialogue(letter,audit_student(s))):
                self.assertNotRegex(m,r'습니다|세요|주세요|해요|어요|아요')
                plan=request_plan(m,s,previous)
                expected='audit'if i==0 else('handoff'if letter=='B'else'acknowledge')if i==4 else'next_steps'
                self.assertEqual(plan['intent'],expected,(letter,m))
                self.assertEqual(plan['department'],s['department'])
                previous=plan

    def test_negative_connection_request_does_not_handoff(self):
        self.assertIsNone(conversation_intent('담당자 연결하지 마',{'intent':'audit'}))
        self.assertEqual(conversation_intent('짜증나네. 담당자랑 얘기하게 연결해줘',{'intent':'audit'}),'handoff')

    def test_handoff_is_local_packet_not_actual_contact(self):
        p=handoff_packet(load_case('B'),'담당자랑 얘기할래')
        self.assertEqual(p['kind'],'local_handoff_draft')
        self.assertIs(p['external_request_sent'],False)
        self.assertIs(p['connection_established'],False)
        self.assertIsNone(p['receipt_number'])
        self.assertTrue(p['summary']['missing_courses'])

    def test_false_connection_claim_and_future_promise_blocked(self):
        for text in ['담당자와 연결했습니다.','상담을 접수해 드렸어요.','담당자와 연결해 드릴게요.']:
            self.assertNotEqual(safe_opening(text,{'emotion':'분노','uncertain':False}),text)

    def test_repeated_thanks_keeps_closing(self):
        s=load_case('D');p={'intent':'next_steps'}
        for m in ['이해했어, 고마워','고마워']:
            p=request_plan(m,s,p)
            self.assertEqual(p['intent'],'acknowledge')
            self.assertFalse(p['needs_system']);self.assertFalse(p['needs_policy'])

    def test_future_course_year_is_not_admission_cohort(self):
        s=load_case('D');p=request_plan('내 졸업요건 확인해줘',s)
        q=request_plan('그럼 2027년에는 채플이랑 진로와상담 챙기면 되는 거야?',s,p)
        self.assertEqual(q['intent'],'next_steps')
        self.assertEqual(q['cohort'],2022)
        self.assertTrue(q['needs_system'])

class ConversationIntegrationTests(unittest.IsolatedAsyncioTestCase):
    async def test_transient_opening_error_retries_without_disabling_model(self):
        error=RuntimeError('private error body must not be logged');error.status_code=503
        log=Log();rt=Runtime('student_001',{},log,offline=True);rt.online=True;rt.model=Mock()
        writer=Mock();writer.ainvoke=AsyncMock(side_effect=[error,SimpleNamespace(opening='확인한 항목부터 살펴볼게요.')])
        rt.model.with_structured_output.return_value=writer
        with patch('project.asyncio.sleep',new_callable=AsyncMock):
            opening=await rt.write({'message':'짜증나네. 내 졸업요건 확인해줘','analysis':{'emotion':'분노','uncertain':False,'plan':{'intent':'audit'}}})
        self.assertTrue(rt.online);self.assertEqual(writer.ainvoke.await_count,2)
        self.assertEqual(opening,'확인한 항목부터 살펴볼게요.')
        self.assertEqual(next(e for e in log.events if e['event']=='model_retry')['api_status'],503)
        self.assertNotIn('private error body',str(log.events))

    async def test_permission_error_is_not_retried_or_logged_with_body(self):
        error=RuntimeError('secret-url');error.status_code=403
        self.assertFalse(model_error_details(error)['retryable'])
        log=Log();rt=Runtime('student_001',{},log,offline=True);rt.online=True;rt.model=Mock()
        writer=Mock();writer.ainvoke=AsyncMock(side_effect=error);rt.model.with_structured_output.return_value=writer
        await rt.write({'message':'짜증나네','analysis':{'emotion':'분노','uncertain':False,'plan':{'intent':'audit'}}})
        self.assertFalse(rt.online);self.assertEqual(writer.ainvoke.await_count,1)
        self.assertNotIn('secret-url',str(log.events))

    async def test_b_d_multi_turn_flows_use_real_mcp_and_preserve_facts(self):
        student_file=session_file('D');scenarios=[]
        for letter in ['B','D']:
            log=Log();turns=[];history=[];previous={}
            async with create_runtime('case_'+letter,log,offline=True,student_file=student_file)as(graph,rt):
                audit=await rt.call('check_requirements')
                for i,message in enumerate(build_dialogue(letter,audit)):
                    start=len(log.events)
                    out=await execute_turn(graph,rt,message,history,previous,SimpleNamespace(decision='approve'),log)
                    turns.append(summarize_turn(message,out,log.events[start:]))
                    self.assertFalse(out['verified']['issues'],(letter,i,out['verified']['issues']))
                    if i in (2,3):
                        for name in course_names(audit):self.assertIn(name,out['reply'])
                        self.assertIn('내년',out['reply'])
                        self.assertIn('확정할 수는 없어요',out['reply'])
                    history.append({'user':message,'assistant':out['reply']});previous=out['analysis']['plan']
                if letter=='B':
                    self.assertIn('handoff',graph.get_graph().nodes)
                    self.assertIn('직접 위 문의처로 연락',out['reply'])
                    denied=unpack(await rt.tools['prepare_handoff'].ainvoke({'student_id':'case_D','reason':'연결'}))
                    self.assertIn('error',denied)
                else:
                    self.assertLess(len(out['reply']),200)
                    self.assertNotIn('졸업요건 점검,',out['reply'])
            scenarios.append({'case':letter,'turns':turns})
        report=make_report(scenarios,SimpleNamespace(case=None,offline=True,auto_approve=True),True)
        self.assertTrue(all(report['checks'].values()),report['checks'])

    async def test_rejected_handoff_draft_stays_untransmitted(self):
        student_file=session_file('D');log=Log()
        async with create_runtime('case_B',log,offline=True,student_file=student_file)as(graph,rt):
            with patch('builtins.input',return_value='r'):
                out=await execute_turn(graph,rt,'짜증나네. 담당자랑 직접 얘기하게 연결해줘',[],{},SimpleNamespace(decision='ask'),log)
            self.assertEqual(out['status'],'rejected')
            self.assertIs(out['handoff']['external_request_sent'],False)

if __name__=='__main__':unittest.main()
