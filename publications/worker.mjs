const root = 'https://digital.nhs.uk/data-and-information/publications/statistical/';
const population = /^patients-registered-at-a-gp-practice(?:\/(?:january|february|march|april|may|june|july|august|september|october|november|december)-20\d{2})?$/;
const exportPath = /^exports\/[0-9a-f]{2}\/[0-9a-f]{6}\/(?:qof[_0-9]+(?:_v[0-9]+)?|gp-reg-pat-prac-(?:sing-age-)?all|gp-reg-pat-prac-sing-age-female)\.zip$/i;
const prevalence = /^quality-and-outcomes-framework-achievement-prevalence-and-exceptions-data(?:\/20\d{2}-\d{2})?$/;

export default {
  async fetch(request) {
    if (request.method !== 'GET') return new Response(null, { status: 405, headers: { Allow: 'GET' } });
    const url = new URL(request.url);
    const path = url.pathname.slice(1);
    const archive = exportPath.test(path);
    if (url.search || !(archive || population.test(path) || prevalence.test(path))) {
      return new Response(null, { status: 404 });
    }
    const official = archive ? 'https://files.digital.nhs.uk/' + path.slice('exports/'.length) : root + path;
    const upstream = await fetch(official, {
      redirect: 'manual',
      headers: { 'User-Agent': 'PointFinanceBuddy/1.0 (+https://github.com/drmccodes/point-finance-buddy)' },
    });
    const type = upstream.headers.get('content-type') ?? '';
    const expected = archive ? !type.includes('text/html') : type.includes('text/html');
    if (!upstream.ok || !expected) {
      await upstream.body?.cancel();
      return new Response(null, {
        status: upstream.status === 404 ? 404 : 502,
        headers: { 'X-NHS-Upstream-Status': String(upstream.status) },
      });
    }
    // The response is source data. Browsers must not execute any upstream HTML.
    return new Response(upstream.body, {
      headers: {
        'Content-Type': 'application/octet-stream',
        'X-Content-Type-Options': 'nosniff',
        'Cache-Control': 'public, max-age=900',
      },
    });
  },
};
