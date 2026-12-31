export async function fetchAllRecords(supabase, pageSize = 1000) {
    if (!Number.isInteger(pageSize) || pageSize < 1) {
        throw new RangeError('pageSize must be a positive integer');
    }

    const records = [];
    for (let offset = 0; ; offset += pageSize) {
        const page = await supabase
            .from('class-manage')
            .select('*')
            .order('날짜', { ascending: false })
            .order('id', { ascending: true })
            .range(offset, offset + pageSize - 1);

        if (page.error) throw page.error;
        if (!Array.isArray(page.data)) {
            throw new Error('Supabase response did not include a record list');
        }
        records.push(...page.data);
        if (page.data.length < pageSize) return records;
    }
}
