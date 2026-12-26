/* Research Navigator: opt-in Cloudflare Web Analytics.
   No token -> no third-party tracking. Never sends paper titles, abstracts, searches, or favorites. */
(async () => {
  try {
    const response = await fetch('./data/analytics.json', { cache: 'no-store' });
    if (!response.ok) return;
    const config = await response.json();
    if (config.enabled !== true || config.provider !== 'cloudflare') return;
    if (typeof config.token !== 'string' || !/^[a-f0-9]{32}$/i.test(config.token)) return;
    const beacon = document.createElement('script');
    beacon.defer = true;
    beacon.src = 'https://static.cloudflareinsights.com/beacon.min.js';
    beacon.setAttribute('data-cf-beacon', JSON.stringify({token: config.token}));
    document.head.appendChild(beacon);
  } catch (_) { /* Analytics must never break the website */ }
})();
