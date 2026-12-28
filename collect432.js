// Optional host adapter for the connected public-search tool. No site requests.
// Supply an inspected Atlas plan, the host's search function and a private
// append-only sink. Never run downloaded text or send the target LEI mapping.
async function collect432(plan, search, append, completed = []) {
    const ids = new Set(plan.jobs.map(job => job.id));
    if (plan.version !== '4.3.2' || plan.max_hits !== 5 ||
        plan.jobs.length > 30 || ids.size !== plan.jobs.length ||
        completed.some(id => !ids.has(id))) {
        throw new Error('Invalid search plan');
    }
    for (const {id, query} of plan.jobs) {
        if (completed.includes(id)) continue;
        const start = Date.now();
        let status, blocks = [];
        try {
            const result = await search({
                system1_search_query: [{q: query}], response_length: 'short'
            });
            if (result.isError) throw new Error('Search unavailable');
            blocks = result.content.filter(b => b.type === 'text').map(b => b.text);
            status = blocks.length ? 'received' : 'empty';
        } catch {
            status = 'error';
        }
        await append({id, status, blocks, ms: Date.now() - start});
    }
}

if (typeof module !== 'undefined') module.exports = collect432;
