const repository = 'point-finance-buddy';
const api = 'https://api.github.com';
const endpoint = `${api}/repos/drmccodes/${repository}/actions/workflows/refresh.yml`;
const headers = {
  Accept: 'application/vnd.github+json',
  'X-GitHub-Api-Version': '2022-11-28',
  'User-Agent': 'point-finance-buddy-scheduler',
};

function base64url(bytes) {
  return btoa(String.fromCharCode(...bytes)).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
}

function der(tag, bytes) {
  const size = bytes.length;
  const length = size < 128 ? [size] : size < 256 ? [0x81, size] : [0x82, size >> 8, size & 255];
  return Uint8Array.of(tag, ...length, ...bytes);
}

export async function applicationJWT(appId, pem, time = Date.now()) {
  const bytes = Uint8Array.from(atob(pem.replace(/-----[^-]+-----|\s/g, '')), character => character.charCodeAt(0));
  // GitHub downloads RSA keys as PKCS#1. Web Crypto expects PKCS#8.
  const algorithm = [0x30, 0x0d, 0x06, 0x09, 0x2a, 0x86, 0x48, 0x86, 0xf7, 0x0d, 0x01, 0x01, 0x01, 0x05, 0x00];
  const pkcs8 = pem.includes('BEGIN RSA PRIVATE KEY')
    ? der(0x30, Uint8Array.of(0x02, 0x01, 0x00, ...algorithm, ...der(0x04, bytes))) : bytes;
  const method = 'RSASSA-PKCS1-v1_5';
  const key = await crypto.subtle.importKey('pkcs8', pkcs8, { name: method, hash: 'SHA-256' }, false, ['sign']);
  const now = Math.floor(time / 1000);
  const encode = value => base64url(new TextEncoder().encode(JSON.stringify(value)));
  const message = `${encode({ alg: 'RS256', typ: 'JWT' })}.${encode({ iat: now - 60, exp: now + 300, iss: appId })}`;
  const signature = await crypto.subtle.sign(method, key, new TextEncoder().encode(message));
  return `${message}.${base64url(new Uint8Array(signature))}`;
}

async function dispatchToken(env, request) {
  if (env.GITHUB_ACTIONS_TOKEN) return env.GITHUB_ACTIONS_TOKEN;
  const { GITHUB_APP_ID: appId, GITHUB_INSTALLATION_ID: installation, GITHUB_APP_PRIVATE_KEY: key } = env;
  if (!appId || !/^\d+$/.test(installation ?? '') || !key) {
    throw new Error('Configure the repository-scoped GitHub App or GITHUB_ACTIONS_TOKEN');
  }
  const jwt = await applicationJWT(appId, key);
  const response = await request(`${api}/app/installations/${installation}/access_tokens`, {
    method: 'POST',
    headers: { ...headers, Authorization: `Bearer ${jwt}`, 'Content-Type': 'application/json' },
    body: JSON.stringify({ repositories: [repository], permissions: { actions: 'write' } }),
  });
  if (!response.ok) throw new Error(`GitHub installation authentication failed: ${response.status}`);
  const { token } = await response.json();
  if (typeof token !== 'string' || !token) throw new Error('GitHub returned no installation token');
  return token;
}

export async function checkAndDispatch(when, env, request = fetch) {
  const month = when.getUTCMonth();
  const firstDay = month === 0 ? 20 : 5;
  const since = new Date(Date.UTC(when.getUTCFullYear(), month, firstDay)).toISOString();
  const filter = new URLSearchParams({ branch: 'main', created: `>=${since}`, per_page: '30' });
  const response = await request(`${endpoint}/runs?${filter}`, { headers });
  if (!response.ok) throw new Error(`Could not check workflow runs: ${response.status}`);
  const { workflow_runs: runs } = await response.json();
  if (runs.some(run => run.status !== 'completed' || run.conclusion === 'success')) return;
  const token = await dispatchToken(env, request);
  const dispatch = await request(`${endpoint}/dispatches`, {
    method: 'POST',
    headers: { ...headers, Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' },
    body: JSON.stringify({ ref: 'main' }),
  });
  if (!dispatch.ok) throw new Error(`Workflow dispatch failed: ${dispatch.status}`);
}

export default {
  scheduled(event, env, ctx) {
    ctx.waitUntil(checkAndDispatch(new Date(event.scheduledTime), env));
  },
};
