"""Minimal MCP server with `add`, `read_file`, `list_files`,
`explain_structure`, `find_callers`, and `impact_of_change` tools.

Built against `mcp[cli]` 2.x, where the old `mcp.server.fastmcp.FastMCP`
was renamed to `mcp.server.mcpserver.MCPServer`
(see https://py.sdk.modelcontextprotocol.io/v2/migration/#fastmcp-renamed-to-mcpserver).

Run with the MCP Inspector for local development:
    uv run mcp dev src/code_structure_mcp/server.py

Run directly over stdio (e.g. for a client config):
    uv run python src/code_structure_mcp/server.py

By default, file-accessing tools are sandboxed to this project's root
folder. Set CODE_STRUCTURE_BASE_DIR to point them at a different folder
instead:
    CODE_STRUCTURE_BASE_DIR=C:\\aiworkspace\\code-agent uv run mcp dev src/code_structure_mcp/server.py
"""

import os
from pathlib import Path

import tree_sitter
import tree_sitter_python
from mcp.server.mcpserver import MCPServer

# `mcp dev` looks for a module-level MCPServer instance named `mcp`,
# `server`, or `app`.
mcp = MCPServer("code-structure")

_PYTHON_LANGUAGE = tree_sitter.Language(tree_sitter_python.language())
_PYTHON_PARSER = tree_sitter.Parser(_PYTHON_LANGUAGE)

# The project root, used as the default base folder when
# CODE_STRUCTURE_BASE_DIR isn't set.
_PROJECT_ROOT = Path(__file__).resolve().parents[2]


def _determine_base_dir() -> Path:
    """CODE_STRUCTURE_BASE_DIR 환경변수가 설정되어 있으면 그 경로를 기준
    폴더로 쓰고, 없으면 프로젝트 루트를 기준 폴더로 쓴다. 기준 폴더가
    실제로 존재하는 폴더가 아니면 서버 시작 시점에 바로 에러를 낸다."""
    env_value = os.environ.get("CODE_STRUCTURE_BASE_DIR")
    base_dir = Path(env_value).expanduser().resolve() if env_value else _PROJECT_ROOT
    if not base_dir.is_dir():
        raise NotADirectoryError(
            f"CODE_STRUCTURE_BASE_DIR이 가리키는 폴더가 없습니다: {base_dir}"
        )
    return base_dir


# read_file / list_files / explain_structure / find_callers /
# impact_of_change는 이 폴더 밖에 접근할 수 없다. CODE_STRUCTURE_BASE_DIR로
# 바꿀 수 있으며, 이 값은 import 시점에 한 번 고정된다(요청마다 바뀌지 않음).
BASE_DIR = _determine_base_dir()


def _resolve_within_base(path_str: str) -> Path:
    """Resolve `path_str` (relative to BASE_DIR, or absolute) and make sure
    it stays inside BASE_DIR. Raises ValueError otherwise."""
    raw = Path(path_str)
    candidate = (raw if raw.is_absolute() else BASE_DIR / raw).resolve()
    if candidate != BASE_DIR and not candidate.is_relative_to(BASE_DIR):
        raise ValueError(f"기준 폴더({BASE_DIR}) 밖의 경로는 접근할 수 없습니다: {candidate}")
    return candidate


@mcp.tool()
def add(a: int, b: int) -> int:
    """Add two integers together."""
    return a + b


@mcp.tool()
def read_file(path: str) -> str:
    """기준 폴더 안에 있는 텍스트 파일의 내용을 읽어서 문자열로 반환한다.

    Args:
        path: 기준 폴더 기준 상대 경로 또는 절대 경로.

    파일이 없거나, 폴더이거나, 읽기 권한이 없거나, 기준 폴더 밖을 가리키거나,
    텍스트로 디코딩할 수 없는 등 어떤 이유로든 읽을 수 없으면 예외를 던지는
    대신 "읽을 수 없음: (이유)" 형태의 문자열을 반환한다.
    """
    try:
        target = _resolve_within_base(path)
    except ValueError as e:
        return f"읽을 수 없음: {e}"

    if not target.exists():
        return f"읽을 수 없음: 파일이 존재하지 않습니다 ({target})"
    if target.is_dir():
        return f"읽을 수 없음: 파일이 아니라 폴더입니다 ({target})"

    try:
        return target.read_text(encoding="utf-8")
    except PermissionError:
        return f"읽을 수 없음: 읽기 권한이 없습니다 ({target})"
    except UnicodeDecodeError:
        return f"읽을 수 없음: 텍스트로 디코딩할 수 없습니다. 바이너리 파일일 수 있습니다 ({target})"
    except OSError as e:
        return f"읽을 수 없음: {e}"


@mcp.tool()
def list_files(path: str) -> str:
    """기준 폴더 안에 있는 폴더의 파일·하위 폴더 목록을 문자열로 반환한다.

    Args:
        path: 기준 폴더 기준 상대 경로 또는 절대 경로. 빈 문자열("")을 넘기면
            기준 폴더 자체의 목록을 반환한다.

    결과는 한 줄에 항목 하나씩, "폴더  이름" 또는 "파일  이름" 형식으로 나열된다.
    대상 폴더가 없거나, 폴더가 아니거나, 읽기 권한이 없거나, 기준 폴더 밖을
    가리키는 등 어떤 이유로든 나열할 수 없으면 예외를 던지는 대신
    "읽을 수 없음: (이유)" 형태의 문자열을 반환한다.
    """
    try:
        target = _resolve_within_base(path)
    except ValueError as e:
        return f"읽을 수 없음: {e}"

    if not target.exists():
        return f"읽을 수 없음: 폴더가 존재하지 않습니다 ({target})"
    if not target.is_dir():
        return f"읽을 수 없음: 폴더가 아니라 파일입니다 ({target})"

    try:
        entries = sorted(target.iterdir(), key=lambda p: p.name)
    except PermissionError:
        return f"읽을 수 없음: 읽기 권한이 없습니다 ({target})"
    except OSError as e:
        return f"읽을 수 없음: {e}"

    if not entries:
        return "(빈 폴더)"

    return "\n".join(f"{'폴더' if p.is_dir() else '파일'}  {p.name}" for p in entries)


def _unwrap_decorated(node: tree_sitter.Node) -> tree_sitter.Node:
    """`@decorator` 뒤에 오는 def/class는 tree-sitter에서 decorated_definition
    노드로 감싸진다. 실제 function_definition/class_definition 노드를 꺼낸다."""
    if node.type == "decorated_definition":
        for child in node.children:
            if child.type in ("function_definition", "class_definition"):
                return child
    return node


def _node_name(node: tree_sitter.Node) -> str:
    name_node = node.child_by_field_name("name")
    if name_node is None or name_node.text is None:
        return "<이름 없음>"
    return name_node.text.decode("utf-8")


@mcp.tool()
def explain_structure(path: str) -> str:
    """파이썬 소스 파일을 tree-sitter로 파싱해서 함수/클래스/메서드 구조를 트리 문자열로 반환한다.

    Args:
        path: 기준 폴더 기준 상대 경로 또는 절대 경로를 갖는 .py 파일.

    최상위(top-level) 클래스와 함수만 나열하고, 클래스 아래에는 그 클래스에
    직접 속한 메서드를 들여써서 나열한다. `@decorator`가 붙은 정의도 인식한다.
    중첩 함수/중첩 클래스, 클래스가 아닌 곳의 메서드는 나열하지 않는다.

    출력 형식 예:
        class Server
          - start (line 10)
          - stop (line 25)
        def helper (line 40)

    경로가 기준 폴더 밖이거나, 파일이 없거나, .py 파일이 아니거나, 읽을 수
    없거나, 파이썬 문법 오류로 파싱에 실패하면 예외를 던지는 대신
    "구조를 분석할 수 없음: (이유)" 형태의 문자열을 반환한다.
    """
    try:
        target = _resolve_within_base(path)
    except ValueError as e:
        return f"구조를 분석할 수 없음: {e}"

    if not target.exists():
        return f"구조를 분석할 수 없음: 파일이 존재하지 않습니다 ({target})"
    if target.is_dir():
        return f"구조를 분석할 수 없음: 파일이 아니라 폴더입니다 ({target})"
    if target.suffix != ".py":
        return f"구조를 분석할 수 없음: 파이썬(.py) 파일이 아닙니다 ({target})"

    try:
        source = target.read_bytes()
    except PermissionError:
        return f"구조를 분석할 수 없음: 읽기 권한이 없습니다 ({target})"
    except OSError as e:
        return f"구조를 분석할 수 없음: {e}"

    tree = _PYTHON_PARSER.parse(source)
    if tree.root_node.has_error:
        return f"구조를 분석할 수 없음: 파이썬 문법 오류가 있어 파싱에 실패했습니다 ({target})"

    lines: list[str] = []
    for node in tree.root_node.children:
        node = _unwrap_decorated(node)

        if node.type == "class_definition":
            lines.append(f"class {_node_name(node)}")
            body = node.child_by_field_name("body")
            if body is not None:
                for member in body.children:
                    member = _unwrap_decorated(member)
                    if member.type == "function_definition":
                        method_line = member.start_point[0] + 1
                        lines.append(f"  - {_node_name(member)} (line {method_line})")

        elif node.type == "function_definition":
            func_line = node.start_point[0] + 1
            lines.append(f"def {_node_name(node)} (line {func_line})")

    if not lines:
        return "(함수나 클래스가 없습니다)"

    return "\n".join(lines)


def _iter_project_python_files() -> list[Path]:
    """BASE_DIR 아래의 .py 파일을 재귀적으로 찾는다. 숨김 폴더(.git, .venv 등)와
    __pycache__ 안의 파일은 프로젝트 소스가 아니므로 제외한다."""
    files: list[Path] = []
    for candidate in BASE_DIR.rglob("*.py"):
        parent_parts = candidate.relative_to(BASE_DIR).parts[:-1]
        if any(part.startswith(".") or part == "__pycache__" for part in parent_parts):
            continue
        files.append(candidate)
    return files


def _find_call_nodes(node: tree_sitter.Node, function_name: str) -> list[tree_sitter.Node]:
    """`node` 이하에서 `function_name(...)` 형태의 직접 호출 노드를 전부 찾는다.

    `obj.function_name(...)`처럼 속성을 통한 메서드 호출은 이름이 같아도
    잡지 않는다 (call의 function 필드가 identifier가 아니라 attribute)."""
    matches: list[tree_sitter.Node] = []
    if node.type == "call":
        func_node = node.child_by_field_name("function")
        if (
            func_node is not None
            and func_node.type == "identifier"
            and func_node.text is not None
            and func_node.text.decode("utf-8") == function_name
        ):
            matches.append(node)
    for child in node.children:
        matches.extend(_find_call_nodes(child, function_name))
    return matches


@mcp.tool()
def find_callers(function_name: str) -> str:
    """기준 폴더 안의 모든 .py 파일을 tree-sitter로 파싱해서, 주어진 이름의
    함수를 정의(def)가 아니라 "호출"하는 위치를 전부 찾아 목록으로 반환한다.

    Args:
        function_name: 호출 위치를 찾을 함수 이름.

    기준 폴더(BASE_DIR) 밖은 뒤지지 않으며, 숨김 폴더(.git, .venv 등)와
    __pycache__ 안의 파일도 대상에서 제외한다. `foo(...)` 형태의 직접 호출만
    찾고, `obj.foo(...)`처럼 속성을 통한 메서드 호출은 이름이 같아도 잡지
    않는다. 개별 파일을 읽거나 파싱할 수 없으면 그 파일만 조용히 건너뛰고
    나머지 스캔은 계속한다.

    출력 형식 예:
        'add' 호출 위치:
        - src/code_structure_mcp/tests.py:12
        - src/code_structure_mcp/main.py:30

    호출이 하나도 없으면 "호출하는 곳 없음"을 반환한다.
    """
    results: list[str] = []

    for py_file in sorted(_iter_project_python_files()):
        try:
            source = py_file.read_bytes()
        except OSError:
            continue

        tree = _PYTHON_PARSER.parse(source)
        rel = py_file.relative_to(BASE_DIR).as_posix()
        for call_node in _find_call_nodes(tree.root_node, function_name):
            results.append(f"{rel}:{call_node.start_point[0] + 1}")

    if not results:
        return "호출하는 곳 없음"

    lines = [f"'{function_name}' 호출 위치:"]
    lines.extend(f"- {r}" for r in results)
    return "\n".join(lines)


def _all_call_nodes(node: tree_sitter.Node) -> list[tree_sitter.Node]:
    """node 이하의 모든 call 노드를 이름 필터 없이 전부 찾는다."""
    matches: list[tree_sitter.Node] = []
    if node.type == "call":
        matches.append(node)
    for child in node.children:
        matches.extend(_all_call_nodes(child))
    return matches


def _enclosing_function_name(node: tree_sitter.Node) -> str | None:
    """call 노드에서 위로 올라가며 그 호출을 담고 있는 가장 가까운 함수(또는
    메서드) 정의의 이름을 찾는다. 모듈 최상위처럼 어떤 함수에도 속하지 않은
    호출이면 None을 반환한다."""
    parent = node.parent
    while parent is not None:
        if parent.type == "function_definition":
            return _node_name(parent)
        parent = parent.parent
    return None


def _build_reverse_call_graph() -> dict[str, set[str]]:
    """기준 폴더 안의 모든 .py 파일을 훑어 "이 함수를 호출하는 함수들"의
    역방향 호출 그래프를 만든다. 키는 호출당하는 함수 이름, 값은 그 함수를
    직접 호출하는 함수(또는 메서드) 이름의 집합이다. find_callers와 마찬가지로
    함수 이름만으로 매칭하고(파일 구분 없음), obj.foo(...) 같은 속성 호출과
    어떤 함수에도 속하지 않은 모듈 최상위 호출은 제외한다."""
    graph: dict[str, set[str]] = {}
    for py_file in _iter_project_python_files():
        try:
            source = py_file.read_bytes()
        except OSError:
            continue

        tree = _PYTHON_PARSER.parse(source)
        for call_node in _all_call_nodes(tree.root_node):
            func_node = call_node.child_by_field_name("function")
            if func_node is None or func_node.type != "identifier" or func_node.text is None:
                continue
            caller = _enclosing_function_name(call_node)
            if caller is None:
                continue
            callee = func_node.text.decode("utf-8")
            graph.setdefault(callee, set()).add(caller)
    return graph


@mcp.tool()
def impact_of_change(function_name: str) -> str:
    """지정한 함수를 고쳤을 때 영향받을 수 있는 함수들을, 그 함수를 호출하는
    함수 -> 그 함수를 또 호출하는 함수 -> ... 순으로 단계별로 재귀 추적해서
    반환한다.

    Args:
        function_name: 영향 범위를 추적할 함수 이름 (변경 대상).

    동작:
    - find_callers와 같은 방식으로 기준 폴더(BASE_DIR) 안의 모든 .py 파일을
      tree-sitter로 훑어 "누가 누구를 직접 호출하는지" 역방향 호출 그래프를
      만든다. foo(...) 형태의 직접 호출만 집계하고 obj.foo(...) 같은 속성
      호출은 제외하며, 숨김 폴더(.git, .venv 등)와 __pycache__는 대상에서
      제외한다.
    - 대상 함수를 직접 호출하는 함수들을 1단계로 모으고, 그 함수들을
      호출하는 함수들을 2단계로 모으는 식으로 더 이상 새로운 함수가 나오지
      않을 때까지 반복한다.
    - 이미 방문한 함수는 다시 방문하지 않도록 방문 집합(visited)으로
      추적하므로, 순환 호출(A가 B를, B가 다시 A를 부르는 경우 등)이 있어도
      무한루프에 빠지지 않는다.
    - 함수 이름만으로 매칭하므로(파일 구분 없음) 서로 다른 파일의 동명
      함수는 하나로 합쳐지며, 어떤 함수 안에도 속하지 않은 모듈 최상위
      호출은 집계하지 않는다.

    출력 형식 예:
        '_resolve_within_base' 를 고치면 영향받는 함수:
        [1단계 - 직접 호출] read_file, list_files, explain_structure
        [2단계 - 간접] some_caller
        총 4개 함수 영향

    영향받는 함수가 하나도 없으면
    "'{function_name}' 를 고쳐도 영향받는 함수 없음"을 반환한다.
    """
    graph = _build_reverse_call_graph()

    visited = {function_name}
    frontier = {function_name}
    levels: list[list[str]] = []

    while True:
        next_frontier: set[str] = set()
        for name in frontier:
            next_frontier |= graph.get(name, set())
        next_frontier -= visited
        if not next_frontier:
            break
        levels.append(sorted(next_frontier))
        visited |= next_frontier
        frontier = next_frontier

    if not levels:
        return f"'{function_name}' 를 고쳐도 영향받는 함수 없음"

    lines = [f"'{function_name}' 를 고치면 영향받는 함수:"]
    for depth, funcs in enumerate(levels, start=1):
        label = "직접 호출" if depth == 1 else "간접"
        lines.append(f"[{depth}단계 - {label}] {', '.join(funcs)}")

    total = sum(len(funcs) for funcs in levels)
    lines.append(f"총 {total}개 함수 영향")
    return "\n".join(lines)


if __name__ == "__main__":
    mcp.run()
