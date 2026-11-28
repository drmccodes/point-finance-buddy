import { generateKeyPairSync, verify } from "node:crypto";
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { applicationJWT, checkAndDispatch } from './worker.mjs';

const retry = new Date('2027-04-12T08:19:00Z');

test('failed or missed dispatch is retried within the April window', async () => {
  let dispatched = false;
  await checkAndDispatch(retry, { GITHUB_ACTIONS_TOKEN: 'fixture' }, async (url, options) => {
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
    await checkAndDispatch(retry, { GITHUB_ACTIONS_TOKEN: 'fixture' }, async url => {
      assert.ok(!url.endsWith('/dispatches'));
      return Response.json({ workflow_runs: [run] });
    });
  }
});

test('the GitHub App signer supports the native GitHub private key format', async () => {
  const { privateKey, publicKey } = generateKeyPairSync('rsa', { modulusLength: 2048 });
  const pem = privateKey.export({ format: 'pem', type: 'pkcs1' });
  const [header, payload, signature] = (await applicationJWT('123', pem, 1000000)).split('.');
  assert.deepEqual(JSON.parse(Buffer.from(payload, 'base64url')), { iat: 940, exp: 1300, iss: '123' });
  assert.ok(verify('sha256', Buffer.from(`${header}.${payload}`), publicKey, Buffer.from(signature, 'base64url')));
});
