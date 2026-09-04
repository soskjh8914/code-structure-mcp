# code-structure-mcp

파이썬 코드를 "글자"가 아니라 "구조"로 이해해서, Claude 같은 AI가 코드를 더 똑똑하게 분석할 수 있게 도와주는 작은 [MCP](#mcp가-뭔데) 서버입니다.

---

## 1. 이게 뭐야

한마디로: **AI 에이전트한테 "이 함수 고치면 뭐가 깨져?"를 물어볼 수 있게 해주는 도구 모음**입니다.

Claude 같은 AI 코딩 어시스턴트한테 파이썬 프로젝트를 붙여주면, 파일을 열어서 어떤 클래스·함수·메서드가 있는지 보여주고, 어떤 함수를 누가 호출하는지 찾아주고, 그 함수를 고쳤을 때 연쇄적으로 영향받는 함수들을 단계별로 추적해줍니다. 코드를 진짜 문법 구조로 파싱해서 보기 때문에, 단순 텍스트 검색보다 훨씬 정확합니다.

> **MCP가 뭔데?**
> Model Context Protocol의 줄임말로, AI 모델이 외부 도구·데이터에 연결할 수 있게 해주는 공통 규격이에요. "AI용 USB-C 포트"라고 생각하면 편합니다 — 이 규격만 맞추면 어떤 AI든 이 서버가 제공하는 도구들을 가져다 쓸 수 있어요.

## 2. 왜 만들었어

AI한테 "이 함수 쓰는 데 다 어디야?"라고 물어보면, 보통 `grep`으로 함수 이름을 텍스트 검색합니다. 근데 이게 은근히 부정확해요:

- 주석이나 문자열 안에 같은 글자가 있어도 걸림 (오탐)
- `obj.add()`처럼 다른 객체의 메서드인데 이름만 같아도 걸림 (오탐)
- 반대로 "이 함수를 고치면 연쇄적으로 뭐가 영향받는지"는 애초에 `grep`으로는 답할 수 없는 질문 (grep은 "누가 이 글자를 포함하는가"만 알지, "누가 누구를 부르는가"라는 관계는 모름)

이 문제를 풀려면 코드를 텍스트가 아니라 **진짜 문법 구조**로 읽어야 합니다. 그래서 [tree-sitter](#tree-sitter가-뭔데)로 파이썬 코드를 [AST](#ast가-뭔데)로 파싱하고, 그 트리 위에서 "이 호출은 진짜 함수 호출인가", "이 호출은 어느 함수 안에서 일어났나"를 정확히 구분해서 답합니다.

> **tree-sitter가 뭔데?**
> 소스 코드를 실제 프로그래밍 언어 문법에 맞춰 파싱해주는 라이브러리예요. 텍스트를 글자 뭉치로 보는 게 아니라 "이건 클래스 정의, 이건 함수 호출, 이건 변수"처럼 의미 단위로 쪼개줍니다.
>
> **AST가 뭔데?**
> Abstract Syntax Tree(추상 구문 트리)의 줄임말. 코드를 "몇 번째 줄에 무슨 글자"가 아니라 "이 클래스 안에 이 메서드, 그 안에 이 호출"처럼 나무(tree) 모양으로 표현한 것. tree-sitter가 코드를 파싱하면 바로 이 AST가 나옵니다.

## 3. 무슨 도구가 있어

| 도구 | 하는 일 |
|---|---|
| `list_files(path)` | 폴더 안의 파일·하위 폴더 목록을 보여줌 |
| `read_file(path)` | 파일 내용을 텍스트로 읽어옴 |
| `explain_structure(path)` | 파이썬 파일 하나를 열어서 클래스/함수/메서드 구조를 트리로 보여줌 |
| `find_callers(function_name)` | 이 함수를 **정의가 아니라 호출**하는 곳을 프로젝트 전체에서 찾아줌 |
| `impact_of_change(function_name)` | 이 함수를 고치면 연쇄적으로 영향받는 함수들을 단계별로 추적해줌 |

**`explain_structure` 예시** — `server.py`에서 `providers.py`를 분석하면:

```
class AgentError
class LLMProvider
  - ask (line 31)
class GeminiProvider
  - __init__ (line 49)
  - ask (line 53)
def get_provider (line 303)
```

**`find_callers` 예시** — `find_callers("_resolve_within_base")`:

```
'_resolve_within_base' 호출 위치:
- src/code_structure_mcp/server.py:86
- src/code_structure_mcp/server.py:119
- src/code_structure_mcp/server.py:180
```

**`impact_of_change` 예시** — `impact_of_change("_resolve_within_base")`:

```
'_resolve_within_base' 를 고치면 영향받는 함수:
[1단계 - 직접 호출] explain_structure, list_files, read_file
총 3개 함수 영향
```

순환 호출(A가 B를 부르고 B가 다시 A를 부르는 경우)이 있어도 이미 확인한 함수는 다시 안 보기 때문에 무한루프에 안 빠집니다.

## 4. 어떻게 설치하고 써

**설치** ([uv](https://docs.astral.sh/uv/) 필요):

```bash
git clone https://github.com/soskjh5382/code-structure-mcp.git
cd code-structure-mcp
uv sync
```

의존성은 `uv add "mcp[cli]" tree-sitter tree-sitter-python`으로 추가된 것들입니다 (`mcp[cli]`가 MCP 서버/클라이언트 SDK, 나머지 둘이 파이썬 코드 파싱용).

**Claude Code에 등록**해서 지금 이 프로젝트 자체를 분석하게 하려면:

```bash
claude mcp add code-structure -- uv run mcp run "C:\aiworkspace\code-structure-mcp\src\code_structure_mcp\server.py"
```

**다른 프로젝트를 분석**하고 싶으면 `CODE_STRUCTURE_BASE_DIR` 환경변수로 기준 폴더를 지정하면 됩니다 (안 주면 이 프로젝트 자체가 기준 폴더):

```bash
claude mcp add code-structure-agent -e CODE_STRUCTURE_BASE_DIR="C:\분석하고싶은\폴더" -- uv run mcp run "C:\aiworkspace\code-structure-mcp\src\code_structure_mcp\server.py"
```

> 💡 Windows에서 Git Bash로 위 명령어를 칠 때는 경로를 꼭 따옴표로 감싸세요. 안 그러면 백슬래시(`\`)가 이스케이프 문자로 먹혀서 `C:\aiworkspace\code-agent`가 `C:aiworkspacecode-agent`처럼 깨집니다.

**로컬에서 도구만 테스트**해보고 싶으면 (브라우저로 열리는 MCP Inspector 사용):

```bash
uv run mcp dev src/code_structure_mcp/server.py
```

## 5. 안전장치

`read_file`, `list_files`, `explain_structure`, `find_callers`, `impact_of_change` 전부 **기준 폴더(`BASE_DIR`) 밖에는 절대 접근하지 않습니다.** 기준 폴더는 기본값이 이 프로젝트 루트고, `CODE_STRUCTURE_BASE_DIR` 환경변수로 다른 폴더를 가리키게 바꿀 수 있는데, 어느 쪽이든 그 폴더 밖으로 나가는 경로(`../../etc/passwd` 같은 것 포함)는 다 막힙니다.

밖으로 나가려는 요청은 에러를 던지지 않고 이런 친절한 메시지로 돌아옵니다:

```
읽을 수 없음: 기준 폴더(C:\aiworkspace\code-structure-mcp) 밖의 경로는 접근할 수 없습니다: C:\aiworkspace\outside.txt
```

## 6. 어떻게 만들었나

한 번에 다 만든 게 아니라 도구를 하나씩 추가하면서 매번 실제 MCP 클라이언트로 붙여서 동작을 확인하며 쌓았습니다:

1. 도구 하나 없는 최소 MCP 서버부터 시작 (`mcp[cli]` SDK, `MCPServer` 인스턴스만 있는 상태)
2. `add(a, b)` — 도구 등록·호출이 제대로 되는지 확인하는 용도의 가장 단순한 도구
3. `read_file` / `list_files` — 파일 시스템 접근 + 기준 폴더 밖 차단 안전장치 도입
4. `explain_structure` — tree-sitter로 파이썬 파일을 파싱해서 함수/클래스/메서드 구조를 뽑아냄
5. `find_callers` — 프로젝트 전체를 스캔해서 특정 함수의 "호출" 위치를 찾음 (정의가 아니라 호출만, 속성 접근 호출은 제외)
6. `impact_of_change` — 모든 파일의 호출 관계로 역방향 그래프를 만들고, 대상 함수부터 BFS로 단계별 영향 범위를 추적 (방문 집합으로 순환 호출 방지)
7. `BASE_DIR`을 프로젝트 루트에 고정하지 않고 `CODE_STRUCTURE_BASE_DIR` 환경변수로 바꿀 수 있게 일반화 (안전장치는 유지한 채 기준점만 유연하게)

**기술 스택**: Python 3.14+, [uv](https://docs.astral.sh/uv/), [`mcp[cli]`](https://github.com/modelcontextprotocol/python-sdk) 2.x, [tree-sitter](https://tree-sitter.github.io/tree-sitter/) + tree-sitter-python
