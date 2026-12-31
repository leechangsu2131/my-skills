import ast
from pathlib import Path


def test_archived_club_cleanup_has_no_executable_old_code():
    archive = Path(__file__).resolve().parents[1] / "legacy" / "neis_club_delete_dups.py"
    tree = ast.parse(archive.read_text(encoding="utf-8"))
    assert all(
        isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant)
        or isinstance(node, ast.Assign)
        and isinstance(node.value, ast.Constant)
        and isinstance(node.value.value, str)
        for node in tree.body
    )
