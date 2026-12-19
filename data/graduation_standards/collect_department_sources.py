"""한신대 공식 공개 지침을 보관한다. 규정/확인 상태는 별도 규칙 파일에서 관리한다."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
import hashlib
import json
import re
import struct
import zlib
import requests
import pymupdf
import olefile

ROOT=Path(__file__).resolve().parent
DEST=ROOT/'sources'/'departments'
DEST.mkdir(parents=True,exist_ok=True)
SOURCES=[
 ('D01','컴퓨터공학부 내규 이미지','https://www.hs.ac.kr/sites/sce/contents/images/2023/06/20230621_140011330_55273.jpg','sce_operating_rules.jpg','2020-08-15','image_reviewed'),
 ('D02','구 컴퓨터공학부 교육과정: 제공 연도 2021','https://www.hs.ac.kr/sce/11208/subview.do','sce_curriculum.html',None,'2021_only_not_2022_curriculum'),
 ('D03','컴퓨터공학부 전공인정 및 중복 이수 금지 공지','https://www.hs.ac.kr/sce/11214/subview.do?enc=Zm5jdDF8QEB8JTJGYmJzJTJGc2NlJTJGMjIyOSUyRjMyOTE1MSUyRmFydGNsVmlldy5kbyUzRg%3D%3D','sce_recognition_notice.html','2026-07-21','reviewed'),
 ('D04','컴퓨터공학부 인정과목 및 중복 금지 표','https://www.hs.ac.kr/dext5editordata/2026/07/20260721_143345720_04951.jpeg','sce_recognition_20260721.jpeg','2026-07-21','image_reviewed'),
 ('D05','AI·SW학 운영 지침 2026.09 개정','https://www.hs.ac.kr/aisw/16989/subview.do','aisw_major_rules.html','2026-09','reviewed'),
 ('D06','AI·SW계열 세부전공 운영 지침 2026.09 개정','https://www.hs.ac.kr/aisw/16990/subview.do','aisw_tracks_rules.html','2026-09','reviewed'),
 ('D07','AI·SW 운영 지침 통합 PDF: 9월 개정 전 자료','https://www.hs.ac.kr/sites/kor/files/AISW계열5전공_AISW학_지침 통합본.pdf','aisw_previous_rules.pdf','2026-01-01','historical_compare_to_D05_D06'),
 ('D08','AI·SW 복수전공 학생 졸업논문 신청 공지','https://www.hs.ac.kr/bbs/aisw/3140/331127/artclView.do','aisw_double_thesis_notice.html','2026-08-31','reviewed'),
 ('D09','미디어영상광고홍보학 전공부여기준','https://www.hs.ac.kr/bbs/hsad/1565/64676/download.do','hsad_major_rules_20260226.pdf','2026-02-26','reviewed'),
 ('D10','미디어영상광고홍보학 졸업논문 지침: 2026-2 공지 첨부','https://www.hs.ac.kr/bbs/hsad/1565/68819/download.do','hsad_thesis_rules_20260325_latest.pdf','2026-03-25','reviewed'),
 ('D11','미디어영상광고홍보학 2026-2 졸업논문 이수 안내','https://www.hs.ac.kr/bbs/hsad/1565/333763/artclView.do','hsad_thesis_notice_20260921.html','2026-09-21','reviewed'),
 ('D12','독일어문화학 졸업지침','https://www.hs.ac.kr/bbs/kor/844/68116/download.do','german_graduation_20260701.pdf','2026-07-01','reviewed'),
 ('D13','영미문화학 2026-2 졸업요건','https://portal.hs.ac.kr/bbs/kor/838/68793/download.do','english_graduation_2026_2.pdf','2026-06-01','reviewed'),
 ('D14','한국사학 졸업지침','https://www.hs.ac.kr/bbs/kor/839/64113/download.do','history_graduation_2026.pdf','2025-05-28','reviewed_with_internal_conflicts'),
 ('D15','철학 졸업지침','https://www.hs.ac.kr/bbs/kor/845/61079/download.do','philosophy_graduation.pdf',None,'reviewed_nonretroactive_clause'),
 ('D16','디지털영상문화콘텐츠학 졸업지침','https://portal.hs.ac.kr/bbs/kor/2161/64268/download.do','digital_content_graduation.pdf','2024-03-01','reviewed_with_typo'),
 ('D17','한국어문학 졸업지침','https://www.hs.ac.kr/bbs/kor/3100/66648/download.do','korean_graduation_20260309.hwp','2025-12-01','hwp_text_reviewed'),
 ('D18','한국어문학 세부전공 졸업요건','https://www.hs.ac.kr/bbs/kor/3100/64078/download.do','korean_track_rules.pdf',None,'reviewed'),
 ('D19','경영학 내규 및 시행세칙','https://www.hs.ac.kr/bbs/inno/1615/66733/download.do','business_graduation.pdf','2023-10-17','reviewed'),
 ('D20','경영학 2026-2 졸업논문 서류 안내','https://www.hs.ac.kr/bbs/inno/1615/333076/artclView.do','business_notice_20260915.html','2026-09-15','reviewed'),
 ('D21','IT경영학 2025.08.06 개정 지침 원본','https://www.hs.ac.kr/bbs/itm/1895/68738/download.do','it_business_rules_20250806.doc','2025-08-06','doc_body_not_extracted_use_D22'),
 ('D22','IT경영학 세미나1·2 이수 및 면제 안내','https://www.hs.ac.kr/bbs/itm/1895/332404/artclView.do','it_business_notice_20260910.html','2026-09-10','reviewed'),
 ('D23','IT경영학 종전 PDF 지침','https://www.hs.ac.kr/bbs/kor/866/63615/download.do','it_business_graduation.pdf',None,'historical_use_current_notice_D22'),
 ('D24','국제경제학 졸업지침','https://www.hs.ac.kr/bbs/kor/867/67868/download.do','international_economics_20260512.pdf','2026-05-12','reviewed_amendments_override_summary'),
 ('D25','경제학 졸업지침','https://hs.ac.kr/bbs/kor/855/63216/download.do','economics_graduation_202507.pdf','2025-07-02','reviewed'),
 ('D26','빅데이터융합학·응용통계학 논문 지침','https://www.hs.ac.kr/bbs/hsstats/1196/67327/download.do','statistics_graduation_2025.pdf','2025-1학기','reviewed'),
 ('D27','빅데이터융합학 2026-2 논문·대체자격증 공지','https://www.hs.ac.kr/bbs/hsstats/1196/333254/artclView.do','statistics_notice_20260916.html','2026-09-16','reviewed'),
 ('D28','휴먼서비스계열 졸업지침','https://www.hs.ac.kr/bbs/kor/2429/68137/download.do','human_services_group_20260701.pdf','2026-07-01','reviewed_not_department_exam_rules'),
 ('D29','특수체육학 졸업지침','https://www.hs.ac.kr/bbs/kor/860/67359/download.do','sports_graduation_20260421.pdf','2026-04-21','reviewed'),
 ('D30','사회학과 구 학과 내규','https://www.hs.ac.kr/bbs/hssocio/2205/45217/download.do','sociology_rules_20200817.pdf','2020-08-17','historical_current_applicability_pending'),
 ('D31','수리금융학 졸업요건 개정 HWP','https://www.hs.ac.kr/bbs/finmath/2241/58909/download.do','financial_math_graduation_202409.hwp','2024-09','historical_compare_current_D36'),
 ('D32','금융공학 2026-2 졸업시험 안내','https://www.hs.ac.kr/finmath/11323/subview.do?enc=Zm5jdDF8QEB8JTJGYmJzJTJGZmlubWF0aCUyRjIyNDElMkYzMzMxMzAlMkZhcnRjbFZpZXcuZG8lM0Y%3D','financial_math_notice_2026_2.html','2026-09-15','reviewed'),
 ('D33','사회복지학 2026-2 졸업시험 재시험 안내','https://portal.hs.ac.kr/bbs/kor/858/338590/artclView.do','social_welfare_notice_20261119.html','2026-11-19','notice_only_full_rules_require_portal'),
 ('D34','동아시아통상학 졸업번역 공지','https://www.hs.ac.kr/eact/16899/subview.do?enc=Zm5jdDF8QEB8JTJGYmJzJTJGZWFjdCUyRjMxMzAlMkYzMTQ3NDIlMkZhcnRjbFZpZXcuZG8lM0Y%3D','east_asia_trade_notice.html','2026-04-06','notice_only_thresholds_pending'),
 ('D35','한국어문학 지침 안내 게시물','https://www.hs.ac.kr/bbs/kor/3100/196895/artclView.do','korean_rules_notice.html','2026-03-09','reviewed'),
 ('D36','금융공학 졸업지침 2026.02 개정','https://www.hs.ac.kr/bbs/finmath/2241/68781/download.do','financial_engineering_graduation_202602.pdf','2026-02','reviewed'),
]

class PlainText(HTMLParser):
    def __init__(self):super().__init__();self.parts=[];self.skip=0
    def handle_starttag(self,tag,attrs):
        if tag in ('script','style'):self.skip+=1
    def handle_endtag(self,tag):
        if tag in ('script','style'):self.skip=max(0,self.skip-1)
    def handle_data(self,s):
        if not self.skip and s.strip():self.parts.append(s.strip())

def hwp_text(path):
    out=[]
    with olefile.OleFileIO(path) as doc:
        compressed=bool(struct.unpack_from('<I',doc.openstream('FileHeader').read(),36)[0]&1)
        sections=sorted(x for x in doc.listdir() if len(x)==2 and x[0]=='BodyText' and x[1].startswith('Section'))
        for section in sections:
            data=doc.openstream(section).read()
            if compressed:data=zlib.decompress(data,-15)
            pos=0
            while pos+4<=len(data):
                header=struct.unpack_from('<I',data,pos)[0];pos+=4
                tag=header&1023;size=header>>20
                if size==4095:size=struct.unpack_from('<I',data,pos)[0];pos+=4
                payload=data[pos:pos+size];pos+=size
                if tag!=67:continue
                units=list(struct.unpack('<'+'H'*(len(payload)//2),payload));i=0;chars=[]
                while i<len(units):
                    c=units[i]
                    if c in list(range(1,10))+[11,12]+list(range(14,24)):i+=8;continue
                    if c in [10,13]:chars.append('\n')
                    elif c>=32:chars.append(chr(c))
                    i+=1
                out.append(''.join(chars))
    return '\n'.join(out)

def collect(row):
    ident,title,url,name,revision,status=row
    path=DEST/name
    if not path.exists():
        response=requests.get(url,timeout=50);response.raise_for_status();path.write_bytes(response.content)
    blob=path.read_bytes()
    if name.endswith('.pdf'):
        doc=pymupdf.open(path)
        text='\n\n'.join(f'PDF {i+1}쪽\n'+page.get_text() for i,page in enumerate(doc))
        path.with_suffix('.txt').write_text(text,encoding='utf-8')
    elif name.endswith('.html'):
        parser=PlainText();parser.feed(blob.decode('utf-8',errors='replace'))
        path.with_suffix('.txt').write_text('\n'.join(parser.parts),encoding='utf-8')
    elif name.endswith('.hwp'):
        path.with_suffix('.txt').write_text(hwp_text(path),encoding='utf-8')
    return {'id':ident,'title':title,'url':url,'file':str(path.relative_to(ROOT)).replace('\\','/'),
            'revision_or_publication':revision,'checked_on':'2026-11-27','review_status':status,
            'sha256':hashlib.sha256(blob).hexdigest()}

if __name__=='__main__':
    with ThreadPoolExecutor(max_workers=4) as pool:rows=list(pool.map(collect,SOURCES))
    (ROOT/'department_sources.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(f'Saved {len(rows)} official sources')
