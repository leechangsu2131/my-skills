import test from 'node:test';
import assert from 'node:assert/strict';
import { fetchAllRecords } from '../src/lib/fetch-all-records.mjs';

function pagedClient(rows, failAt = -1) {
    const offsets = [];
    const orders = [];
    return {
        offsets,
        orders,
        from() { return this; },
        select() { return this; },
        order(column, options) { orders.push([column, options]); return this; },
        range(start, end) {
            offsets.push([start, end]);
            if (start === failAt) return Promise.resolve({ data: null, error: new Error('mock page failure') });
            return Promise.resolve({ data: rows.slice(start, end + 1), error: null });
        },
    };
}

for (const count of [0, 1, 999, 1000, 1001, 2000]) {
    test(`loads ${count} records without a page gap`, async () => {
        const rows = Array.from({ length: count }, (_, id) => ({ id }));
        const client = pagedClient(rows);
        const result = await fetchAllRecords(client);
        assert.deepEqual(result, rows);
        const expectedOffsets = [];
        for (let start = 0; start <= count; start += 1000) {
            expectedOffsets.push([start, start + 999]);
            if (start + 1000 > count) break;
        }
        assert.deepEqual(client.offsets, expectedOffsets);
        assert.deepEqual(client.orders, Array(client.offsets.length).fill([
            ['날짜', { ascending: false }], ['id', { ascending: true }],
        ]).flat());
    });
}

test('does not return a partial list when a later page fails', async () => {
    const rows = Array.from({ length: 1001 }, (_, id) => ({ id }));
    const client = pagedClient(rows, 1000);
    await assert.rejects(fetchAllRecords(client), /mock page failure/);
});

test('rejects an invalid page size', async () => {
    await assert.rejects(fetchAllRecords(pagedClient([]), 0), RangeError);
});
