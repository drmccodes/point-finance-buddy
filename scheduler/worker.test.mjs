import { generateKeyPairSync, verify } from "node:crypto";
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { applicationJWT, checkAndDispatch, discoverNhsPages } from './worker.mjs';

const retry = new Date('2027-04-12T08:19:00Z');

test('failed or missed dispatch is retried within the April window', async () => {
  let dispatched = false;
  await checkAndDispatch(retry, { GITHUB_ACTIONS_TOKEN: 'fixture' }, async (url, options) => {
    if (url.endsWith('/dispatches')) {
      dispatched = true;
      assert.equal(options.method, 'POST');
      assert.deepEqual(JSON.parse(options.body), { ref: 'main', inputs: {source_manifest: 'fixture-manifest'} });
      return new Response(null, { status: 204 });
    }
    assert.match(decodeURIComponent(url), /2027-04-05T00:00:00/);
    return Response.json({ workflow_runs: [{ status: 'completed', conclusion: 'failure' }] });
  }, async () => 'fixture-manifest');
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

test('discovery follows new releases and corrected ZIP links, never third-party links', async () => {
  const base = 'https://digital.nhs.uk/data-and-information/publications/statistical/';
  const q = base+'quality-and-outcomes-framework-achievement-prevalence-and-exceptions-data';
  const p = base+'patients-registered-at-a-gp-practice';
  const z = 'https://files.digital.nhs.uk/AA/123ABC/';
  const manifest = JSON.parse(await discoverNhsPages(new Date('2027-09-05T08:30Z'),{},async (_,url)=>{
    if(url===q) return ['2023-24','2024-25','2025-26','2026-27'].map(x=>q+'/'+x);
    if(url===p) return ['august-2027','september-2027','october-2027'].map(x=>p+'/'+x);
    if(url.startsWith(q+'/')) return [z+'QOF_2627_v3.zip','https://example.com/QOF_2627.zip'];
    return [z+'gp-reg-pat-prac-all.zip',z+'gp-reg-pat-prac-sing-age-female.zip'];
  }));
  assert.equal(manifest.date,'2027-09-05');
  assert.ok(manifest.pages[q].includes(q+'/2026-27'));
  assert.ok(!manifest.pages[q].includes(q+'/2023-24'));
  assert.deepEqual(manifest.pages[q+'/2026-27'],[z+'QOF_2627_v3.zip']);
  assert.ok(!Object.hasOwn(manifest.pages,p+'/october-2027'));
});

test('missing latest annual release fails closed', async () => {
  await assert.rejects(discoverNhsPages(new Date('2027-09-05T08:30Z'),{},async (_,url)=>url.includes('quality-and-outcomes')?['2023-24','2024-25','2025-26'].map(x=>url+'/'+x):[url+'/august-2027']), /Expected annual QOF releases/);
});
