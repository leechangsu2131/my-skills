"""schedule.py 에 같은 이름의 함수를 두 번 정의하지 않는다 (ISSUE-9).

파이썬은 뒤의 정의만 쓰므로 앞의 것은 실행되지 않는 죽은 코드이고, 고칠 때 앞쪽을 고쳐 놓고
효과가 없다고 헤매기 쉽다. 새로 만들 때 같은 이름을 겹쳐 쓰지 않게 막는다.
"""
import ast
import collections
import pathlib

SOURCE = pathlib.Path(__file__).resolve().parents[1] / "schedule.py"


def test_no_module_level_name_is_defined_twice():
    tree = ast.parse(SOURCE.read_text(encoding="utf-8"))
    counts = collections.Counter(
        node.name for node in tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
    )
    assert [name for name, n in counts.items() if n > 1] == []
