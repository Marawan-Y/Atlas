// Standalone, no network. Run with node tests/collect432.js.
const assert = require('node:assert/strict');
const collect = require('../collect432.js');

async function test() {
    const plan = {version: '4.3.2', max_hits: 5, jobs: ['a','b','c'].map(
        id => ({id, query: 'test ' + id}))};
    const lines = [];
    let calls = 0;
    async function search(request) {
        ++calls;
        const q = request.system1_search_query[0].q;
        assert.equal(q, 'test ' + 'abc'[calls-1]);
        if (q === 'test b') throw new Error('test outage');
        return {content: q === 'test a' ? [{type:'text', text:'sample'}] : []};
    }
    await assert.rejects(collect(plan,search,async row => {
        lines.push(row);
        throw new Error('test interruption');
    }), /interruption/);
    await collect(plan,search,row => lines.push(row),lines.map(row => row.id));
    assert.deepEqual(lines.map(r => r.status),['received','error','empty']);
    assert.equal(calls,3);
    await assert.rejects(collect({...plan,jobs:Array(31).fill(plan.jobs[0])},search,() => {}));
    await assert.rejects(collect(plan,search,() => {},['unknown']));
    assert.equal(calls,3);
}
test().catch(error => { console.error(error); process.exitCode = 1; });
