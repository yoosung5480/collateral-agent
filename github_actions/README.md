# github_actions_test

# 깃허브 액션이란?
리눅스 명령어의 집합!
- 공식 링크 : https://docs.github.com/en/actions/get-started/quickstart
- 공부하기 좋은 링크 : https://hackjsp.tistory.com/72
- 공식 workflow 모음 링크 : https://github.com/marketplace/actions/



## 깃허브 액션 구성요소
- Event : 어떤일이 발생하는지에 대해서 "지정" (워크플로우 동작 조건 이벤트 설정)
- Workflows : Event발생시에 어떤 일을 할지에 대해서 지정, 내부에 1개 이상의 jobs를 수행
  - Jobs : 기본적으로 job들은 병렬로 실행되며, 쉘스크립트를 통해서 step을 정의, 병렬이나, 순차로 지정할수 있음
    - action  : 재사용 가능한 공개 엑션들이 있다. `action check out` 등등 - 마치 라이브러리라고 생각.
    - step    : 배시스크립트 기반 수행할 코드
    - 각 Job은 각각의 Runner에서 실행된다. Docker container또는 VM이라고 볼 수 있다.
- 깃허브에서 제공해주는 우분투 컴퓨터에서 수행된다 생각하면 된다.

---

# 간단한 워크플로우 생성

## 디렉토리생성
`root/.github/workflow`에 아래 파일 생성

### workflow이름.yml

#### Workflow syntax for GitHub Actions
https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax

```yml
name : work1                # 워크플로우 이름
on:
  push:
    branches:               # 브랜치 설정
      - main
jobs:                       # job선언
  hello1:                   # job중, hello1 실행.
    runs-on : ubuntu-latest # 우분투 환경 설정
    steps:
      - name : sayHi        # 실행기능 이름
        run: echo "Hi"      # 실행기능 내용
      - name: Wait for 10 sec
        run : sleep 10
      - name: sayMyName
        run : echo "${{github.actor}}"
  hello2:
    runs-on : ubuntu-latest
    steps:
      - name : sayHi
        run: echo "Hi"
      - name: Wait for 20 sec
        run : sleep 20
      - name: sayMyName
        run : echo "${{github.actor}}"
```

> 위 워크플로우는 20+10초 총, 30초가 걸려서 실행됏을까? 정답은 아니요.
> 워크플로우의 jobs는 병렬로 실행된다. sequential한 작업은 jub내에서 name-run 의 시퀀스로 표현해야한다.


#### 아무것도 없이 가능

`git commit --allow-empty -m "..."` 