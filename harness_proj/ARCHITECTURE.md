# Page Module 아키텍처

페이지 하나를 독립적인 구현·수정·테스트 단위로 관리한다.
기능을 수정할 때는 해당 페이지의 `types.ts`와 `use{Page}.ts`부터 읽고, 공통 조회·저장 규칙은 `src/shared/api/`에서 수정한다. 레이아웃과 CSS는 해당 View·CSS 영역에서 관리한다.

## 디렉토리와 책임

```text
src/
├── main.tsx                         # React 시작점·공통 CSS
├── app/App.tsx                      # HashRouter·페이지 구성
├── pages/
│   └── {pageName}/                   # 없는 경로 안내
└── shared/
    ├── api/                         # shopApi·업무 규칙·저장 어댑터
    ├── domain/                      # 공통 타입·검증
    ├── data/                        # 최초 실행용 seedProducts
    ├── hooks/                       # 공유 구독·장바구니·피드백
    ├── lib/                         # 이야기·이미지·오류 처리
    ├── types.ts                     # CartModel·LayoutData 등 공통 계약
    └── ui/
        └── {elementName}/                 # 토큰·공통 CSS·컨트롤
```

공통 UI는 `shared/ui/<컴포넌트>/`에 둔다. 실제 브랜드 값은 `public/brand.js`에 선언하며 `index.html`이 앱보다 먼저 읽는다.

각 페이지는 다음 여섯 파일을 기본으로 가진다. `{page}`는 `product-detail`, `{Page}`는 `ProductDetail`처럼 표기한다.

```text
{page}/
├── index.ts
├── types.ts
├── {Page}Page.tsx
├── {Page}View.tsx
├── use{Page}.ts
└── {Page}.module.css
```

판매자의 `DescriptionEditorView.tsx`, `StoryEditor.module.css`처럼 페이지 전용 하위 UI를 추가할 수 있다. 외부에 공개하지 않으며 같은 View 의존성 규칙을 따른다. 편집기의 선택·드래그 등 상태와 동작은 `useSeller.ts`가 소유하고 types의 계약으로 전달한다. private 구현 테스트도 페이지 폴더에 둔다.

## 파일별 의존성

화살표는 왼쪽 파일이 오른쪽 파일을 import한다는 뜻이다.

```mermaid
flowchart TD
    App[app/App.tsx] --> Index[page/index.ts]
    Index --> Page[PagePage.tsx]
    Index -. 타입 공개 .-> Types[types.ts]
    Page --> Hook[usePage.ts]
    Page --> View[PageView.tsx]
    Hook --> Types
    Hook --> Logic[shared API·Hook·업무 함수]
    View --> Types
    View --> CSS[Page.module.css]
    View --> UI[shared UI·표시 도구]
    Types -. 공통 타입 .-> Common[shared 타입]
```

| 파일                | 책임                            | 참조 대상                         |
| ------------------- | ------------------------------- | --------------------------------- |
| `index.ts`          | 페이지 공개 진입점              | 해당 Page, 공개할 타입            |
| `{Page}Page.tsx`    | Hook과 View 결합·모델 전달      | 해당 Hook·View                    |
| `use{Page}.ts`      | 상태·가공·요청·이벤트·업무 로직 | 해당 types, 공통 API·함수·Hook    |
| `{Page}View.tsx`    | UI·출력·이벤트 연결             | 해당 types·CSS, 공통 UI·표시 도구 |
| `types.ts`          | 명시적 데이터·콜백 계약         | 필요한 공통 타입만                |
| `{Page}.module.css` | 페이지 스타일                   | CSS 내부 의존성만                 |

React Hook과 라우터의 상태·탐색 기능은 Hook에서 사용한다. `Link` 같은 UI 컴포넌트는 View에서 사용할 수 있다. 표시용 금액 함수·브랜드 설정도 `shared/ui`의 도구다. View에서 API·저장소·업무 Hook을 직접 호출하지 않는다.

---


