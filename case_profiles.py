"""A는 로컬 실제자료, B/C/D는 공개 가능한 가상자료. 실명·학번을 사용하지 않는다."""
import copy
import json
from datetime import datetime
from pathlib import Path
from uuid import uuid4
import config

PRIVATE_A=config.ROOT/'reports/_work/private_case_A/case_A_profile.json'
PUBLIC_CASES=config.DATA/'case_studies.json'

def load_case(letter):
    letter=letter.upper()
    if letter=='A':
        if not PRIVATE_A.exists():raise ValueError('사례 A는 로컬 실제자료가 필요합니다. 공개 저장소에는 포함되지 않습니다.')
        return json.loads(PRIVATE_A.read_text(encoding='utf-8'))
    data=json.loads(PUBLIC_CASES.read_text(encoding='utf-8'))
    return copy.deepcopy(next(s for s in data['students']if s['student_id']=='case_'+letter))

def session_file(selected):
    folder=config.ROOT/'results'/('case_session_'+datetime.now().strftime('%Y%m%d_%H%M%S')+'_'+uuid4().hex[:4])
    folder.mkdir(parents=True)
    rows=[]
    for letter in ('A','B','C','D'):
        if letter=='A'and selected!='A':continue
        try:rows.append(load_case(letter))
        except ValueError:
            if letter==selected:raise
    path=folder/'students.json'
    path.write_text(json.dumps({'notice':'실행별 로컬 사례 사본. A는 실제자료+사용자가정, B/C/D는 가상. 공개 업로드 금지.','students':rows},ensure_ascii=False,indent=2),encoding='utf-8')
    return path
