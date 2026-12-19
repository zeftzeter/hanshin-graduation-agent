import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock,Mock,patch
from project import Analysis,Log,Runtime
from demo_conversation import make_report
import config

def api_error(status):
    e=RuntimeError('private response body must not be logged')
    e.status_code=status
    return e

class ApiRetryTests(unittest.IsolatedAsyncioTestCase):
    def test_sdk_is_configured_for_one_attempt_not_zero_default(self):
        with patch('config.credential_settings',return_value={'key':'fake-test-key','vertexai':True}),patch('langchain_google_genai.ChatGoogleGenerativeAI')as constructor:
            config.create_model()
        self.assertEqual(constructor.call_args.kwargs['timeout'],90)
        self.assertEqual(constructor.call_args.kwargs['max_retries'],1)

    def runtime_with_response(self,effects):
        rt=Runtime('student_001',{},Log(),offline=True)
        rt.online=True;rt.model=Mock()
        call=Mock();call.ainvoke=AsyncMock(side_effect=effects)
        rt.model.with_structured_output.return_value=call
        return rt,call

    async def test_analysis_recovers_from_one_504(self):
        rt,call=self.runtime_with_response([api_error(504),Analysis(emotion='분노',uncertain=False,evidence='짜증나네')])
        with patch('project.asyncio.sleep',new_callable=AsyncMock):
            result=await rt.analyze({'message':'내 졸업요건 확인해봐. 짜증나네.'})
        self.assertTrue(rt.online)
        self.assertEqual(result['method'],'LLM 구조화 출력')
        self.assertEqual(call.ainvoke.await_count,2)
        retry=next(e for e in rt.log.events if e['event']=='model_retry')
        self.assertEqual((retry['stage'],retry['api_status']),('analysis',504))

    async def test_repeated_504_is_bounded_and_labeled(self):
        rt,call=self.runtime_with_response([api_error(504),api_error(504)])
        with patch('project.asyncio.sleep',new_callable=AsyncMock):
            result=await rt.analyze({'message':'내 졸업요건 확인해봐. 짜증나네.'})
        self.assertFalse(rt.online)
        self.assertEqual(call.ainvoke.await_count,2)
        self.assertIn('모델 추정 아님',result['method'])
        failure=next(e for e in rt.log.events if e['event']=='model_unavailable')
        self.assertEqual((failure['stage'],failure['api_status']),('analysis',504))
        self.assertNotIn('private response body',str(rt.log.events))

    async def test_research_call_uses_same_bounded_retry(self):
        rt=Runtime('student_001',{},Log(),offline=True)
        operation=AsyncMock(side_effect=[api_error(503),{'done':True}])
        with patch('project.asyncio.sleep',new_callable=AsyncMock):
            result=await rt.invoke_model(operation,'research')
        self.assertEqual(result,{'done':True})
        self.assertEqual(operation.await_count,2)
        self.assertEqual(next(e for e in rt.log.events if e['event']=='model_retry')['stage'],'research')

    async def test_analysis_permission_failure_is_not_retried(self):
        rt,call=self.runtime_with_response([api_error(403)])
        await rt.analyze({'message':'내 졸업요건 알려줘'})
        self.assertEqual(call.ainvoke.await_count,1)
        self.assertFalse(rt.online)
        self.assertFalse(any(e['event']=='model_retry'for e in rt.log.events))

    def test_entering_one_case_does_not_mean_five_turns_complete(self):
        turn={'intent':'audit','mcp_called':True,'rag_ids':['registration'],'issues':[],
              'academic_items':[],'approval_status':'approved','emotion':'분노','handoff':{}}
        report=make_report([{'case':'B','turns':[turn]}],SimpleNamespace(case='B',offline=True,auto_approve=False),True)
        self.assertFalse(report['checks']['선택한 두 대화 또는 단일 대화 완료'])

if __name__=='__main__':unittest.main()
