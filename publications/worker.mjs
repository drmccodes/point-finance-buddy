const root = 'https://digital.nhs.uk/data-and-information/publications/statistical/';
const population = /^patients-registered-at-a-gp-practice(?:\/(?:january|february|march|april|may|june|july|august|september|october|november|december)-20\d{2})?$/;
const prevalence = /^quality-and-outcomes-framework-achievement-prevalence-and-exceptions-data(?:\/20\d{2}-\d{2})?$/;

export default {
  async fetch(request) {
    if (request.method !== 'GET') return new Response(null, { status: 405, headers: { Allow: 'GET' } });
    const url = new URL(request.url);
    const path = url.pathname.slice(1);
    if (url.search || !(population.test(path) || prevalence.test(path))) {
      return new Response(null, { status: 404 });
    }
    const upstream = await fetch(root + path, {
      redirect: 'manual',
      headers: { 'User-Agent': 'PointFinanceBuddy/1.0 (+https://github.com/drmccodes/point-finance-buddy)' },
    });
    if (!upstream.ok || !upstream.headers.get('content-type')?.includes('text/html')) {
      await upstream.body?.cancel();
      return new Response(null, { status: upstream.status === 404 ? 404 : 502 });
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
