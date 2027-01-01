import sys
from pathlib import Path
from types import SimpleNamespace
import types

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
fake_supabase = types.ModuleType("supabase")
fake_supabase.create_client = lambda *_args, **_kwargs: None
fake_supabase.Client = object
sys.modules.setdefault("supabase", fake_supabase)
import supabase_fetch


class FakeQuery:
    def __init__(self, owner):
        self.owner = owner
        self.offset = 0

    def select(self, _columns):
        return self

    def order(self, column, desc=False):
        self.owner.orders.append((column, desc))
        return self

    def range(self, start, end):
        assert end >= start
        self.offset = start
        self.owner.offsets.append(start)
        return self

    def execute(self):
        return SimpleNamespace(data=self.owner.rows[self.offset:self.offset + self.owner.page_size])


class FakeClient:
    def __init__(self, rows, page_size):
        self.rows, self.page_size = rows, page_size
        self.offsets, self.orders = [], []

    def table(self, _name):
        return FakeQuery(self)


def test_fetch_all_records_reads_boundary_counts_without_gaps_or_duplicates(monkeypatch):
    for count, expected_offsets in [(0, [0]), (1, [0]), (999, [0]), (1000, [0, 1000]),
                                    (1001, [0, 1000]), (2000, [0, 1000, 2000])]:
        client = FakeClient([{"id": i} for i in range(count)], 1000)
        monkeypatch.setattr(supabase_fetch, "_get_client", lambda: client)
        assert [row["id"] for row in supabase_fetch.fetch_all_records()] == list(range(count))
        assert client.offsets == expected_offsets
        assert client.orders == [("날짜", True), ("id", False)] * len(expected_offsets)


def test_fetch_all_records_aborts_on_missing_page_data(monkeypatch):
    class BrokenQuery(FakeQuery):
        def execute(self):
            if self.offset == 0:
                return SimpleNamespace(data=[{"id": i} for i in range(1000)])
            return SimpleNamespace(data=None)

    client = FakeClient([], 1000)
    client.table = lambda _name: BrokenQuery(client)
    monkeypatch.setattr(supabase_fetch, "_get_client", lambda: client)
    import pytest
    with pytest.raises(RuntimeError, match="1000건 뒤"):
        supabase_fetch.fetch_all_records()
