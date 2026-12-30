# 성현회계법인 담보물배분표 자동화

등기부등본, 감정평가서, 공장 및 광업재단 저당법 제6조 목록을 대조해 `담보물배분표.xlsx`를 만듭니다. 웹과 CLI가 같은 문서 분석 및 엑셀 생성 코드를 호출합니다. 웹에서는 작업 이력과 결과 리포트를 확인하고, 산출물을 근거로 질문할 수 있습니다.

## 빠른 시작

프로젝트 루트에서 실행합니다. Python 3.14와 uv 0.13 계열을 기준으로 검증했습니다. `uv sync`가 가상환경을 만들고 프로젝트를 편집 가능한 패키지로 설치합니다.

```bash
uv sync --locked
```

처음 실행할 때 `src/.env.example`을 복사해 `src/.env`에 `OPENAI_API_KEY`를 입력합니다. 이미 파일이 있으면 그대로 사용합니다. 셸에 설정한 환경변수도 사용할 수 있습니다.

```bash
cp -n src/.env.example src/.env
uv run collateral-web
```

[사용자 화면](http://127.0.0.1:8000/)에서 PDF 3개를 선택한 뒤 **Excel 자동화 시작**을 누릅니다. 완료되면 결과 리포트에서 Excel을 내려받을 수 있습니다. **분석 결과로 채팅 시작**을 누르면 검색 인덱스를 만들고 질문을 받습니다.

- [개발자 대시보드](http://127.0.0.1:8000/developer)에서 작업별 호출 수, 토큰, 예상 비용, 산출물 위치를 확인합니다.
- [상태 확인](http://127.0.0.1:8000/api/health)과 [API 문서](http://127.0.0.1:8000/docs)는 모델 키 없이 열 수 있습니다.
- React 빌드 결과가 `web_service/static/`에 있으면 Node.js 없이 실행됩니다. 파일이 없다면 아래 [화면 빌드](#화면-빌드)부터 진행합니다.

개발 중 자동 재시작이 필요하면 다음 명령을 사용합니다.

```bash
uv run uvicorn web_service.server:app --host 127.0.0.1 --port 8000 --reload
```

작업 실행과 대화 세션은 한 서버 프로세스가 관리합니다. 같은 DB에 여러 워커를 연결하면 작업 상태가 달라질 수 있습니다. 서버를 재시작하면 완료된 작업과 대화 기록을 SQLite에서 복원하고, 대기 중이거나 실행 중이던 작업은 중단으로 표시합니다.

## 코드 구조

```text
.
├── pyproject.toml              Python 의존성, 실행 명령, uv_build 설정
├── uv.lock                     Python 의존성 고정 버전
├── src/
│   ├── config.py               환경변수, 모델, 경로, 서버 및 비용 설정
│   ├── main.py                 CLI 인수와 배치 실행
│   ├── documents/
│   │   ├── appraisal/          감정평가서 명세표 분리 및 추출
│   │   ├── mortgage_list/      목록번호별 기계기구 추출
│   │   ├── registry/           등기부 분리, 표제부와 을구 추출
│   │   ├── pdf.py              PDF 첨부, 페이지 렌더링과 분할
│   │   └── workflows.py        세 문서의 병렬 분석
│   ├── pdf_validator/          업로드 헤더 확인, 문서 종류별 LLM 검증
│   ├── excel_generation/
│   │   ├── workflow.py         분석 JSON부터 엑셀 저장까지의 실행 순서
│   │   ├── manifest.py         입력 파일과 산출물 경로 연결
│   │   ├── registry_merge.py   등기부 담보설정 병합
│   │   ├── real_estate.py      부동산 감정평가액 대조
│   │   ├── machinery_base.py   저당목록별 담보 그룹 구성
│   │   ├── machinery_match.py  기계기구와 저당목록 행 대조
│   │   ├── workbook_plan.py    표 작성 계획과 검산
│   │   ├── format_plan.py      엑셀 서식 계획
│   │   ├── writer.py           tables.py와 styles.py를 이용한 엑셀 작성
│   │   └── registry_template.py  기존 등기부 전용 양식과 도구 호출
│   ├── runs/
│   │   ├── service.py          서버가 호출하는 JobService
│   │   ├── worker.py           웹 작업 한 건의 진행, 실패, 종료 처리
│   │   ├── pipeline.py         웹과 CLI가 공유하는 문서 분석 → 엑셀 생성
│   │   ├── clients.py          모델 클라이언트와 비용 추적기 생성
│   │   ├── uploads.py          요청 데이터, 파일명 정리, 업로드 저장
│   │   ├── models.py           작업 및 단계별 상태
│   │   ├── storage.py          SQLite 저장과 복원
│   │   ├── reports.py          결과 리포트, 검색 인덱스, 대화 기록
│   │   └── views.py            작업 조회 응답과 대시보드 집계
│   ├── cost_tracking/          모델 호출별 사용량과 비용 기록
│   └── validate_output.py      기준 엑셀과 셀 비교
├── rag_chat/                   산출물 검색과 대화 처리
├── web_service/
│   ├── server.py               FastAPI 경로, HTTP 오류, 파일 응답
│   ├── frontend/               React 원본, Vite 설정, 브라우저 테스트
│   ├── static/                 Vite가 생성한 HTML, JS, CSS
│   └── runtime/                로컬 작업 폴더와 SQLite DB
├── tests/                      Python 회귀 테스트
├── validator/                  별도 결과 평가 도구
├── formats/                    양식 참고 자료
└── markdowns/                  설계와 업무 문서
```

### 코드를 읽는 순서

1. 웹 요청은 [server.py](web_service/server.py)의 라우트에서 [JobService](src/runs/service.py)를 호출합니다. `submit()`은 작업을 저장한 뒤 백그라운드 스레드를 시작하고 조회 주소를 반환합니다.
2. [JobRunner](src/runs/worker.py)가 파일 저장과 단계별 상태 기록을 맡습니다. [CLI](src/main.py)와 웹은 모두 [process_documents()](src/runs/pipeline.py)를 호출합니다.
3. [parse_documents()](src/documents/workflows.py)가 세 문서를 병렬 분석합니다. 문서별 프롬프트는 각 폴더의 `prompts.py`, 응답 형식은 `models.py`에 있습니다.
4. [generate_workbook()](src/excel_generation/workflow.py)이 대조, 검산, 서식 지정과 저장을 순서대로 수행합니다. 반환값 `WorkbookResult`에 manifest, 표 작성 계획, 서식 계획, 최종 엑셀 경로가 들어 있습니다.
5. 웹은 [Reports](src/runs/reports.py)를 통해 초기 리포트를 작성합니다. 채팅을 시작할 때 [RagChatManager](rag_chat/manager.py)가 작업별 JSON을 색인합니다.

Python 코드에서 직접 호출할 때는 아래 공개 API를 사용합니다.

```python
from src.documents import parse_documents
from src.excel_generation import generate_workbook
from src.pdf_validator import validate_inputs_async
from src.runs import JobService, process_documents
```

## CLI 배치 실행

```bash
uv run collateral-batch \
  --registry "src/datas/등기부등본.pdf" \
  --appraisal "src/datas/감정평가서.pdf" \
  --mortgage-list "src/datas/저당목록.pdf" \
  --output-root "src"
```

인수를 생략하면 [src/config.py](src/config.py)에 지정한 입력 경로와 출력 위치를 사용합니다. `uv run python -m src.main`도 같은 배치를 실행합니다. `uv sync` 후 프로젝트 가상환경을 활성화한 상태라면 기존 `cd src` 후 `python main.py` 방식도 사용할 수 있습니다.

| 구분 | 웹 | CLI |
| --- | --- | --- |
| 입력 확인 | 업로드 시 Base64 디코딩과 PDF 헤더 검사 | 문서 종류별 LLM 순차 검증 후 보고서 저장 |
| 분석 JSON | 작업 폴더의 `framework_output/` | 출력 루트의 `output/` |
| 최종 엑셀 | 작업 폴더의 `final/담보물배분표.xlsx` | 출력 루트의 `<감정평가서 파일명>/담보물배분표.xlsx` |
| 후속 처리 | 초기 리포트와 선택적 질의응답 | 결과 경로, 시간과 비용 출력 |

웹 작업 폴더는 `web_service/runtime/jobs/<job_id>/`입니다. 웹은 이 폴더에, CLI는 감정평가서 이름의 결과 폴더에 `pipeline_artifacts/`를 생성합니다. `run_manifest.json`에서 입력 연결을, `05_excel/workbook_plan.json`에서 검산 결과를, `99_cost_tracking/`에서 실행별 사용량을 확인할 수 있습니다.

등기부 분리만 실행하려면 다음 명령을 사용합니다.

```bash
uv run python -m src.documents.registry.example --split-only
```

## 설정과 데이터

Python 실행 설정은 [src/config.py](src/config.py)에서 관리합니다. 모델만 바꿀 때는 **`src/.env`의 다음 세 줄**을 수정하고 서버를 재시작합니다. CLI는 다음 실행부터 변경 사항을 읽습니다. 셸에 설정한 값이 파일보다 우선합니다. 항목이 없거나 값이 비어 있으면 코드에 지정된 기본값을 사용합니다.

```dotenv
MINI_MODEL_NAME=gpt-5.6-luna
SOL_MODEL_NAME=gpt-5.6-luna
FORMAT_MODEL_NAME=gpt-5.6-luna
```

| 모델 | 웹 | CLI 배치 |
| --- | --- | --- |
| `MINI_MODEL_NAME` | 문서 분리, 감정평가서 추출, 부동산·기계기구 대조, 보고서와 채팅 | 문서 분리와 기본 입력 검증 |
| `SOL_MODEL_NAME` | 등기부와 저당목록 상세 추출 | 세 문서의 상세 추출과 부동산·기계기구 대조 |
| `FORMAT_MODEL_NAME` | 엑셀 서식 계획 | 엑셀 서식 계획 |

문서별 단독 실행 예제는 분리에 `MINI_MODEL_NAME`, 상세 추출에 `SOL_MODEL_NAME`을 사용합니다. 임베딩과 별도 결과 평가기의 모델은 `src/config.py`에서 관리합니다. 결과 평가기는 기존 `validator/.env` 인증 정보를 사용합니다. 평가 가중치는 `EVALUATION_WEIGHTS`로 관리하고, 실행별 JSON 설정은 `--config`로 지정할 수 있습니다.

### 기타 설정

| 설정 | 용도 |
| --- | --- |
| `OPENAI_API_KEY` | 실제 분석과 리포트, 임베딩 및 질문에 사용 |
| `OPENAI_MAX_RETRIES` | 기본 재시도 횟수는 웹 3회, CLI 6회 |
| `OPENAI_REQUEST_TIMEOUT_SECONDS` | 기본 요청 제한 시간 300초 |
| `PDF_VALIDATION_MODEL_NAME` | CLI 입력 형식 검사 모델을 별도 지정. 미지정 시 `MINI_MODEL_NAME` 사용 |
| `USD_KRW_RATE` | 원화 환산에 사용할 환율 |
| `LOCAL_DATABASE_PATH` | SQLite 파일 경로. 기본값은 `web_service/runtime/app.db` |

`src/cost_tracking/pricing.json`에 모델 단가가 없으면 LLM 비용이 0으로 표시될 수 있습니다. 이 경우 호출 수와 토큰을 함께 확인합니다.

실제 분석은 PDF 내용과 추출 데이터를 외부 모델에 전송합니다. 웹은 로컬 사용을 전제로 하며 사용자 인증이 없습니다. API 키, 원본 PDF, 생성된 엑셀, 작업 DB와 검색 인덱스는 로컬에서 관리합니다.

## 화면 빌드

React 소스는 [web_service/frontend/src](web_service/frontend/src)에 있습니다. Node.js 22.12와 npm을 기준으로 합니다.

```bash
npm ci --prefix web_service/frontend
npm run build --prefix web_service/frontend
```

Vite가 `web_service/static/`을 새로 생성합니다. 화면을 수정할 때는 `frontend/src/`를 편집합니다. 개발 서버를 쓰려면 FastAPI를 8000번 포트에서 실행하고 별도 터미널에서 다음 명령을 실행합니다.

```bash
npm run dev --prefix web_service/frontend
```

Vite의 기본 주소는 [사용자 화면](http://localhost:5173/)과 [개발자 화면](http://localhost:5173/developer.html)입니다. `/api` 요청은 FastAPI로 전달됩니다.

## Python 배포 파일 빌드

```bash
uv lock --check
uv build
```

`uv_build`가 `dist/`에 소스 배포본과 wheel을 생성합니다. wheel에는 `src`, `rag_chat`, `web_service`와 이미 빌드된 React 화면이 포함됩니다. `uv build`는 npm을 실행하지 않으므로 React를 변경한 경우 먼저 화면을 빌드합니다. 로컬 설정과 작업 데이터는 패키지에 포함하지 않습니다.

## HTTP API

| 메서드 | 경로 | 동작 |
| --- | --- | --- |
| GET | `/api/health` | 서버 설정과 경로 확인 |
| POST | `/api/jobs` | PDF 3개를 접수하고 작업 ID와 조회 주소 반환 |
| GET | `/api/jobs/{job_id}` | 진행 단계, 오류, 리포트와 대화 조회 |
| GET | `/api/jobs/{job_id}/download` | 완료된 엑셀 다운로드 |
| POST | `/api/jobs/{job_id}/rag/build` | 검색 인덱스 생성 |
| POST | `/api/jobs/{job_id}/chat` | `{"message": "질문"}`을 받아 답변과 근거 반환 |
| GET | `/api/dashboard` | 작업 이력과 상태 집계 |
| GET | `/api/developer/dashboard` | 작업 이력과 비용, 토큰, 호출 수 집계 |

작업 생성 요청의 `registry`, `appraisal`, `mortgageList`는 각각 `filename`과 `contentBase64`를 받습니다. Base64 문자열에서 `data:application/pdf;base64,` 접두사는 제외합니다.

## 검증

```bash
uv run --locked --group test python -m pytest -q
npm test --prefix web_service/frontend
```

Python 테스트는 합성 PDF와 고정된 모델 응답으로 분석, 엑셀 생성, 웹과 CLI 결과 비교, DB 복원, 다운로드 및 채팅을 검사합니다. 브라우저 테스트는 빌드된 화면과 로컬 Chrome을 사용합니다. 두 테스트 모두 실제 API 키가 필요 없습니다.

전체 테스트 중 별도 평가기 검증은 `validator/GT/담보물배분표GT.xlsx`를 사용합니다. 비교 대상인 `우리시스템/휴먼중공업 담보물배분표.xlsx`가 없으면 테스트용 등기부 JSON으로 임시 엑셀을 생성합니다. 로컬 기준 파일 없이 앱 테스트만 실행하려면 `uv run python -m unittest discover -s tests -v`를 사용합니다.

기준 엑셀이 있으면 다음 명령으로 자동 작성 대상 셀을 대조합니다. 별도 평가기는 [validator/README.md](validator/README.md)를 참고합니다.

```bash
uv run python -m src.validate_output "결과/담보물배분표.xlsx" --gt "기준/담보물배분표GT.xlsx"
```
