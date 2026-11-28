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


const nhs = 'https://digital.nhs.uk/data-and-information/publications/statistical/';
const population = nhs + 'patients-registered-at-a-gp-practice';
const prevalence = nhs + 'quality-and-outcomes-framework-achievement-prevalence-and-exceptions-data';
const months = ['january','february','march','april','may','june','july','august','september','october','november','december'];
const zipPattern = /^(?:QOF[_0-9]+(?:_v[0-9]+)?|gp-reg-pat-prac-(?:sing-age-)?(?:all|female))\.zip$/i;

function londonDate(when) {
  const parts = new Intl.DateTimeFormat('en-GB',{timeZone:'Europe/London',year:'numeric',month:'2-digit',day:'2-digit'}).formatToParts(when);
  const get = name => parts.find(part => part.type === name).value;
  return get('year')+'-'+get('month')+'-'+get('day');
}

function cleanLinks(raw) {
  if (!Array.isArray(raw) || raw.length > 10000) throw new Error('Unexpected NHS link response');
  return [...new Set(raw.flatMap(link => {
    if (typeof link !== 'string') return [];
    try {
      const u = new URL(link);
      if (u.protocol !== 'https:' || u.username || u.password || u.port || u.search || u.hash) return [];
      if (u.hostname === 'digital.nhs.uk' && (u.href.startsWith(population+'/') || u.href.startsWith(prevalence+'/'))) return [u.href.replace(/\/$/,'')];
      if (u.hostname === 'files.digital.nhs.uk' && zipPattern.test(u.pathname.split('/').at(-1))) return [u.href];
    } catch {}
    return [];
  }))].sort();
}

async function browserLinks(env, url) {
  if (!env.NHS_BROWSER) throw new Error('NHS_BROWSER binding missing');
  const options = {url, setJavaScriptEnabled: false, gotoOptions: {timeout: 20000}};
  let response = await env.NHS_BROWSER.quickAction('links', options);
  if (response.status === 429) {
    const seconds = Number(response.headers.get('Retry-After') || 11);
    if (!Number.isFinite(seconds) || seconds > 30) throw new Error('NHS browser rate limit: retry later');
    await new Promise(resolve => setTimeout(resolve, Math.max(11,seconds)*1000));
    response = await env.NHS_BROWSER.quickAction('links', options);
  }
  if (!response.ok) throw new Error('NHS browser discovery HTTP '+response.status+' for '+url);
  const body = await response.json();
  if (body.success === false) throw new Error('NHS browser discovery unsuccessful for '+url);
  return body.result ?? body;
}

// Pass only links from official NHS pages, never archive bytes or credentials.
export async function discoverNhsPages(when, env, getLinks = browserLinks) {
  const today = londonDate(when);
  const year = Number(today.slice(0,4));
  const fy = year - (Number(today.slice(5,7)) < 4 ? 1 : 0);
  const reference = (fy+1)+'-01-01';
  const pages = {};
  async function read(page) {
    if (!Object.hasOwn(pages,page)) {
      // Free Browser Run permits one Quick Action per ten seconds.
      if (getLinks === browserLinks && Object.keys(pages).length) await new Promise(resolve => setTimeout(resolve, 10500));
      const links = cleanLinks(await getLinks(env,page));
      if (!links.length) throw new Error('No official links at '+page);
      pages[page] = links;
    }
    return pages[page];
  }
  const q = await read(prevalence);
  const pop = await read(population);
  const seasons = q.filter(url => url.startsWith(prevalence+'/') && /^20\d{2}-\d{2}$/.test(url.slice(prevalence.length+1)) && Number(url.slice(prevalence.length+1,prevalence.length+5)) < year).sort().slice(-3);
  if (seasons.length !== 3 || (Number(today.slice(5,7)) >= 9 && Number(seasons.at(-1).slice(prevalence.length+1,prevalence.length+5)) !== year-1)) throw new Error('Expected annual QOF releases not published');
  const candidates = pop.flatMap(url => {
    const slug = url.slice(population.length+1);
    const match = /^([a-z]+)-(20\d{2})$/.exec(slug);
    if (!url.startsWith(population+'/') || !match || !months.includes(match[1])) return [];
    const date = match[2]+'-'+String(months.indexOf(match[1])+1).padStart(2,'0')+'-01';
    return date <= today && date <= reference ? [{date,url}] : [];
  }).sort((a,b)=>b.date.localeCompare(a.date)).slice(0,3);
  if (!candidates.length) throw new Error('No usable population release');
  let found = false;
  for (const {url} of candidates) {
    const links = await read(url);
    if (links.some(x => x.endsWith('/gp-reg-pat-prac-sing-age-female.zip'))) {found = true; break;}
  }
  if (!found) throw new Error('No female population archive');
  for (const url of seasons) {
    await read(url);
    const january = Number(url.slice(prevalence.length+1,prevalence.length+5))+1;
    await read(population+'/january-'+january);
  }
  // Restrict index entries to those used by the Python selection algorithm.
  pages[prevalence] = seasons;
  pages[population] = candidates.map(x=>x.url);
  for (const page of Object.keys(pages)) {
    if (page !== prevalence && page !== population) pages[page] = pages[page].filter(x=>x.startsWith('https://files.digital.nhs.uk/'));
    if (!pages[page].length) throw new Error('No matching source links at '+page);
  }
  const manifest = JSON.stringify({schema:1,date:today,pages});
  if (manifest.length > 20000) throw new Error('Source manifest too large');
  return manifest;
}

export async function dispatchRefresh(when, env, request = fetch, discover = discoverNhsPages, existingToken = null) {
  const manifest = await discover(when, env);
  const token = existingToken ?? await dispatchToken(env, request);
  const dispatch = await request(endpoint+'/dispatches', {
    method:'POST',
    headers:{...headers,Authorization:'Bearer '+token,'Content-Type':'application/json'},
    body:JSON.stringify({ref:'main',inputs:{source_manifest:manifest}}),
  });
  if (!dispatch.ok) throw new Error('Workflow dispatch failed: '+dispatch.status);
  const result = dispatch.status === 204 ? {} : await dispatch.json();
  console.log('QOF refresh dispatched', {status:dispatch.status, runId:result.workflow_run_id ?? null, date:londonDate(when)});
  return {status:dispatch.status,runId:result.workflow_run_id ?? null};
}

export async function checkAndDispatch(when, env, request = fetch, discover = discoverNhsPages) {
  const local = londonDate(when);
  const [year, month, day] = local.split('-').map(Number);
  const first = month === 1 ? 20 : 5;
  if (![1,4,9].includes(month) || day < first || day > first+21) return;
  const since = new Date(Date.UTC(year,month-1,first)).toISOString();
  const filter = new URLSearchParams({branch:'main',created:'>='+since,per_page:'30'});
  const token = await dispatchToken(env, request);
  const response = await request(endpoint+'/runs?'+filter,{headers:{...headers,Authorization:'Bearer '+token}});
  if (!response.ok) throw new Error('Could not check workflow runs: '+response.status);
  const {workflow_runs:runs} = await response.json();
  if (runs.some(run=>run.status!=='completed'||run.conclusion==='success')) return;
  return dispatchRefresh(when,env,request,discover,token);
}

export default {
  scheduled(event, env, ctx) {
    ctx.waitUntil(checkAndDispatch(new Date(event.scheduledTime), env));
  },
};
