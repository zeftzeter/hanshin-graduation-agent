# 시연 순서

[YouTube 합본 영상 — 14분 1초](https://www.youtube.com/watch?v=_WT6GeKu6Yo) · [소스코드](https://github.com/zeftzeter/hanshin-graduation-agent) · [프로젝트 소개](https://zeftzeter.github.io/hanshin-graduation-agent/)

두 실제 녹화를 합쳤으며, 긴 대기·정지 구간 일부를 생략하고 본문은 1.25배속으로 편집했습니다. 실제 실행 소요시간을 나타내는 영상은 아닙니다. 원본의 질문·조회·답변·검토 순서를 유지했습니다. A의 개인 입력은 공개 저장소에 포함하지 않습니다.

## 영상 챕터

- [00:00 프로젝트 소개 · 실행 환경](https://www.youtube.com/watch?v=_WT6GeKu6Yo&t=0s)
- [00:21 A: 실제자료·인정 가정과 졸업계획](https://www.youtube.com/watch?v=_WT6GeKu6Yo&t=21s)
- [01:45 B: 남은 필수과목](https://www.youtube.com/watch?v=_WT6GeKu6Yo&t=105s)
- [02:39 C: 조기졸업](https://www.youtube.com/watch?v=_WT6GeKu6Yo&t=159s)
- [04:13 같은 질문의 중립 응대](https://www.youtube.com/watch?v=_WT6GeKu6Yo&t=253s)
- [04:54 불안 표현 추가](https://www.youtube.com/watch?v=_WT6GeKu6Yo&t=294s)
- [05:25 분노 표현 추가](https://www.youtube.com/watch?v=_WT6GeKu6Yo&t=325s)
- [06:02 시스템 점수 220→300 변경](https://www.youtube.com/watch?v=_WT6GeKu6Yo&t=362s)
- [06:39 첫 시연 검증](https://www.youtube.com/watch?v=_WT6GeKu6Yo&t=399s)
- [06:52 B·D 연속 대화](https://www.youtube.com/watch?v=_WT6GeKu6Yo&t=412s)
- [09:58 B: 상담 요청과 메모](https://www.youtube.com/watch?v=_WT6GeKu6Yo&t=598s)
- [10:24 D: 학과별 기준·항의 응대](https://www.youtube.com/watch?v=_WT6GeKu6Yo&t=624s)
- [12:48 D: 이해·감사](https://www.youtube.com/watch?v=_WT6GeKu6Yo&t=768s)
- [13:46 연속 대화 검증·코드 안내](https://www.youtube.com/watch?v=_WT6GeKu6Yo&t=826s)

실제 AI를 사용하는 기본 시연은 본인의 키와 모델 권한이 필요합니다. 공개 홈페이지는 소개 자료이고, 에이전트는 로컬 터미널에서 실행합니다.

## 1. 감정 표현과 시스템 정보 변경

```powershell
.\run.ps1 -Mode final -Case B
```

프로그램이 다음 학생 질문을 순서대로 제시합니다. 사용자는 각 답변의 근거를 확인하고 Enter 승인 또는 `r` 거절을 입력합니다.

1. 기본 질문: `내 비교과 마일리지가 졸업 기준을 충족하는지 확인하고 부족한 점수를 알려줘.`
2. 같은 질문에 `졸업 준비 때문에 불안해요.` 추가.
3. 같은 질문에 `졸업 준비 중인데 이제야 부족하다니 너무 화나요. 정말 짜증나요.` 추가.
4. 같은 학생의 실행별 사본 점수만 220→300으로 바꾸고 기본 질문 반복.

첫 세 조건의 비교과 기준은 300, 조회 점수는 220, 부족분은 80입니다. 마지막에는 부족분이 0으로 달라져야 합니다. 비교과 충족과 전체 졸업 판정은 구분합니다.

화면에서 RAG 출처, MCP 도구 호출과 수치, 감정 판단·근거, 안내문과 초안 검토·재개를 확인합니다. 결과는 로컬 `results/final_demo_실행시각/`에 저장합니다. 원본 사례는 유지합니다.

## 2. 항의가 이어지는 B와 이해하는 D

```powershell
.\run.ps1 -Mode conversation
# D만 확인
.\run.ps1 -Mode conversation -Case D
```

B는 다섯 번 항의하며 마지막에 담당자 상담을 직접 요청합니다. 그 전에는 설명을 이어가고, 명시적 요청 후 문의처와 상담 메모를 준비하는지 확인합니다.

D는 처음 세 질문에서 항의하고 네 번째에 이해, 마지막에 감사를 표현합니다. 전공 60학점과 남은 필수과목을 D에게 맞게 재조회하는지 확인합니다. 질문의 감정 변화는 시나리오이며 실제 사용자 효과 실험이 아닙니다.

## 3. 직접 질문과 예외 확인

```powershell
.\run.ps1 -Mode cases -Case D -Evidence
```

```text
내 졸업요건 점검해줘.
학점 다 채웠는데 뭘 더 하라는 거야? 짜증나네.
그럼 내가 먼저 확인해야 하는 건 뭐야?
담당자에게 물어볼 내용을 정리해줘.
/new
/student B
내 비교과 알려줘.
/quit
```

학생을 바꾸거나 새 대화를 시작하면 맥락을 초기화합니다. 없는 ID나 지원하지 않는 학적 조건을 입력했을 때 개인 결과를 추측하지 않는지도 점검할 수 있습니다.

## 실제 동작과 모사 구분

| 실제로 실행 | 수행하지 않는 기능 |
|---|---|
| 로컬 MCP 프로세스 호출, 규정 카드 검색, 모델 호출 | 학교 내부 학사시스템 조회 |
| 안내문 초안 승인·거절, 로컬 문의처·메모 준비 | 졸업 허가, 전화 연결, 학교 접수·예약·발송 |

오프라인 연습은 `-Offline -Retrieval local`을 추가합니다. 자동 승인 연습은 `-Decision approve`를 추가하며, 실제 AI·사람 검토 시연과 구분합니다. 실행 로그는 기본적으로 공개 업로드하지 않습니다.
