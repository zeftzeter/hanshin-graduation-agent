"""9장 FastMCP 서버 기반. 클라이언트가 선택한 가상학생으로 조회 범위를 고정한다."""
import argparse
from fastmcp import FastMCP
from domain import get_student, check_requirements as audit
from conversation_support import handoff_packet

mcp=FastMCP('hanshin-graduation')
SESSION_STUDENT='student_001'
STUDENT_FILE=None

def authorized(student_id):
    return student_id==SESSION_STUDENT

@mcp.tool
def get_student_profile(student_id: str) -> dict:
    """선택된 가상학생의 학번·전공·학적을 조회한다. 다른 학생의 조회는 거절한다."""
    if not authorized(student_id): return {'error':'현재 선택한 학생만 조회할 수 있습니다.'}
    s=get_student(student_id,STUDENT_FILE)
    if not s: return {'error':'없는 가상 학생 ID'}
    return {k:v for k,v in s.items() if k not in {'credits','completed_requirements','course_samples','mileage'}}

@mcp.tool
def get_completed_courses(student_id: str) -> dict:
    """선택한 가상학생의 인정학점·공통필수 이수 횟수·비교과·과목 예시를 조회한다."""
    if not authorized(student_id): return {'error':'현재 선택한 학생만 조회할 수 있습니다.'}
    s=get_student(student_id,STUDENT_FILE)
    if not s: return {'error':'없는 가상 학생 ID'}
    return {k:s[k] for k in ('student_id','credits','completed_requirements','course_samples','mileage')} | {
        'fictional':s.get('fictional',True),'in_progress':s.get('in_progress',{}),
        'classification_note':s.get('classification_note','원자료 이수구분 사용'),
        'notice':'출처·취득·수강 중·사용자가정을 구분한 조회입니다. 전공필수 전체 대조는 추가 확인 대상입니다.'}

@mcp.tool
def check_requirements(student_id: str) -> dict:
    """공식 기준표와 가상 이수내역을 코드로 대조해 충족·미충족·추가 확인 및 부족분과 출처를 반환한다."""
    if not authorized(student_id): return {'error':'현재 선택한 학생만 조회할 수 있습니다.'}
    return audit(student_id,STUDENT_FILE)

@mcp.tool
def prepare_handoff(student_id: str, reason: str) -> dict:
    """현재 학생의 상담 메모와 공식 문의처를 로컬 초안으로 준비한다. 학교 접수·발송·실시간 연결은 하지 않는다."""
    if not authorized(student_id):return {'error':'현재 선택한 학생만 조회할 수 있습니다.'}
    s=get_student(student_id,STUDENT_FILE)
    if not s:return {'error':'없는 학생 ID'}
    return handoff_packet(s,reason)

if __name__=='__main__':
    parser=argparse.ArgumentParser(); parser.add_argument('--student',default='student_001')
    parser.add_argument('--student-file',help='시연용 가상학생 JSON. 경로는 클라이언트가 고정하며 모델 도구에는 노출하지 않음')
    args=parser.parse_args()
    SESSION_STUDENT=args.student; STUDENT_FILE=args.student_file
    mcp.run(show_banner=False)
