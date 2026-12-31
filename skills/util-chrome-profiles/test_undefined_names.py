"""정의 안 된 이름을 쓰는 곳이 없는지(ISSUE-262) — 드물게 지나가는 갈래의 NameError 는 실제로 누를 때까지 안 보인다."""
import builtins
import symtable
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
FILES = sorted(p for p in HERE.glob("*.py") if not p.name.startswith(("test_", "conftest")))


def undefined(source: str, name: str = "x") -> list[tuple[str, int, str]]:
    top_table = symtable.symtable(source, name, "exec")
    known = {s.get_name() for s in top_table.get_symbols() if s.is_assigned() or s.is_imported() or s.is_namespace()}
    known |= set(dir(builtins)) | {"__file__", "__class__"}
    tables, todo = [], [top_table]
    while todo:
        table = todo.pop()
        tables.append(table)
        todo.extend(table.get_children())
        known |= {s.get_name() for s in table.get_symbols() if s.is_declared_global() and s.is_assigned()}
    return [(t.get_name(), t.get_lineno(), s.get_name()) for t in tables for s in t.get_symbols()
            if s.is_global() and s.is_referenced() and s.get_name() not in known]


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.name)
def test_no_undefined_names(path):
    assert undefined(path.read_text(encoding="utf-8"), path.name) == []


def test_checker_finds_a_missing_name():
    assert undefined("def f(a):\n    return a + now_dt\n") == [("f", 1, "now_dt")]
