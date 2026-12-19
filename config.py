"""9장 config.py 기반: 역할·응대·모델 설정. 비밀 값은 저장하지 않는다."""
import os
from pathlib import Path
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parent
DATA = ROOT / 'data'
STANDARDS = DATA / 'graduation_standards'
SERVICE = '한신 졸업길잡이'
MODEL = os.getenv('HANSHIN_MODEL', 'gemini-3.8-flash')
EMBED_MODEL = os.getenv('HANSHIN_EMBED_MODEL', 'gemini-embedding-001')
TOP_K = 4
GRAPH_LIMIT = 20
AGENT_LIMIT = 12
EMOTIONS = ['분노', '불안', '슬픔', '만족', '중립']
STYLE_RULES = {
    '분노': '갑작스러운 졸업요건 안내로 느낀 불편을 짧게 인정한다. 학생을 탓하거나 학교의 잘못을 단정하지 않는다. 달래기 위해 요건 면제·졸업 승인·해결을 약속하지 말고 확인한 항목과 다음 절차를 차분하게 안내한다.',
    '불안': '걱정을 짧게 인정하고 이미 확인한 항목과 다음 확인 순서를 나누어 안내한다.',
    '슬픔': '표현된 어려움을 짧게 인정하고 부담을 줄일 수 있도록 다음 행동을 순서대로 안내한다.',
    '만족': '감사 표현에 짧게 응답하고 요청한 정보만 안내한다.',
    '중립': '감정을 추측하지 말고 확인한 사실과 다음 행동을 간결하게 안내한다.',
}
UNCERTAIN_STYLE = '감정을 단정하지 말고 확인한 사실을 중심으로 안내한다.'
REFERENCE_DATE = '2026-11-27'

def credential_settings():
    """프로젝트 .env 우선, 기존 5장 인증 파일을 읽기 전용으로 재사용."""
    path = ROOT / '.env'
    if not path.exists():
        path = ROOT.parent / 'project_5_revised' / '.env'
    values = dotenv_values(path, encoding='utf-8-sig') if path.exists() else {}
    key = (os.getenv('GOOGLE_API_KEY') or os.getenv('GEMINI_API_KEY')
           or values.get('GOOGLE_API_KEY') or values.get('GEMINI_API_KEY') or '').strip()
    vertex = str(os.getenv('GOOGLE_GENAI_USE_VERTEXAI') or values.get('GOOGLE_GENAI_USE_VERTEXAI') or 'true').lower() == 'true'
    return {'key': key, 'vertexai': vertex, 'file': path}

def create_model():
    from langchain_google_genai import ChatGoogleGenerativeAI
    settings = credential_settings()
    if not settings['key']:
        raise RuntimeError('API_KEY_MISSING')
    # 추적 기능은 명시적으로 꺼 두며 키·원본 오류 문자열을 로그로 남기지 않는다.
    os.environ['LANGSMITH_TRACING'] = 'false'
    # 설치된 연동 패키지는 max_retries를 SDK의 총 attempts로 전달한다.
    # 1은 SDK 단일 시도이며 0은 SDK 기본 재시도 횟수로 돌아가므로 사용하지 않는다.
    return ChatGoogleGenerativeAI(model=MODEL, google_api_key=settings['key'],
        vertexai=settings['vertexai'], temperature=0, timeout=90, max_retries=1,
        max_output_tokens=2400)
