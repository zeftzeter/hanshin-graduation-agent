"""키를 출력하지 않는 환경/실제 API 점검. --api일 때만 소량의 모델 요청을 보낸다."""
import argparse
import importlib.metadata
import json
import sys
import config

def check(api=False):
    packages={}
    for name in ('langchain','langchain-core','langgraph','langchain-google-genai','fastmcp','python-dotenv'):
        try: packages[name]=importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError: packages[name]='MISSING'
    s=config.credential_settings()
    report={'python':sys.executable,'packages':packages,'credential_present':bool(s['key']),
        'credential_file':str(s['file']),'vertexai':s['vertexai'],'model':config.MODEL,'api_tested':api}
    if api:
        try:
            result=config.create_model().invoke('Reply with only OK.')
            report['api_ok']=bool(result.content)
        except Exception as e:
            report.update(api_ok=False,error_type=type(e).__name__)
    (config.ROOT/'results').mkdir(exist_ok=True)
    (config.ROOT/'results'/'environment_check.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False,indent=2))
    return report

if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('--api',action='store_true'); a=p.parse_args()
    r=check(a.api); sys.exit(1 if a.api and not r.get('api_ok') else 0)
