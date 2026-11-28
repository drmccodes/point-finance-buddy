import assert from 'node:assert/strict';
import { test } from 'node:test';
import { checkAndDispatch } from './worker.mjs';

const retry = new Date('2027-04-12T08:19:00Z');

test('failed or missed dispatch is retried within the April window', async () => {
  let dispatched = false;
  await checkAndDispatch(retry, 'fixture', async (url, options) => {
    if (url.endsWith('/dispatches')) {
      dispatched = true;
      assert.equal(options.method, 'POST');
      assert.deepEqual(JSON.parse(options.body), { ref: 'main' });
      return new Response(null, { status: 204 });
    }
    assert.match(decodeURIComponent(url), /2027-04-05T00:00:00/);
    return Response.json({ workflow_runs: [{ status: 'completed', conclusion: 'failure' }] });
  });
  assert.ok(dispatched);
});

test('successful and active workflows suppress further dispatches', async () => {
  for (const run of [{ status: 'in_progress' }, { status: 'completed', conclusion: 'success' }]) {
    await checkAndDispatch(retry, 'fixture', async url => {
      assert.ok(!url.endsWith('/dispatches'));
      return Response.json({ workflow_runs: [run] });
    });
  }
});
