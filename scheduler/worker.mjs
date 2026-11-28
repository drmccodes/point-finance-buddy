const endpoint = 'https://api.github.com/repos/drmccodes/point-finance-buddy/actions/workflows/refresh.yml';

export async function checkAndDispatch(when, token, request = fetch) {
  if (!token) throw new Error('Missing GITHUB_ACTIONS_TOKEN');
  const month = when.getUTCMonth();
  const firstDay = month === 0 ? 20 : 5;
  const since = new Date(Date.UTC(when.getUTCFullYear(), month, firstDay)).toISOString();
  const headers = {
    Accept: 'application/vnd.github+json',
    'X-GitHub-Api-Version': '2022-11-28',
    Authorization: `Bearer ${token}`,
    'User-Agent': 'point-finance-buddy-scheduler',
  };
  const filter = new URLSearchParams({ branch: 'main', created: `>=${since}`, per_page: '30' });
  const response = await request(`${endpoint}/runs?${filter}`, { headers });
  if (!response.ok) throw new Error(`Could not check workflow runs: ${response.status}`);
  const { workflow_runs: runs } = await response.json();
  if (runs.some(run => run.status !== 'completed' || run.conclusion === 'success')) return;
  const dispatch = await request(`${endpoint}/dispatches`, {
    method: 'POST',
    headers: { ...headers, 'Content-Type': 'application/json' },
    body: JSON.stringify({ ref: 'main' }),
  });
  if (!dispatch.ok) throw new Error(`Workflow dispatch failed: ${dispatch.status}`);
}

export default {
  scheduled(event, env, ctx) {
    ctx.waitUntil(checkAndDispatch(new Date(event.scheduledTime), env.GITHUB_ACTIONS_TOKEN));
  },
};
