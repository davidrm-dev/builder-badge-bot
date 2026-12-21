// Corre en la página de Builder Center (mundo MAIN) para leer TU avance en las badges de racha,
// el mismo que ves en tu perfil (por ejemplo "81 de 90 días de visitas"). Ese número es tu racha real en AWS.
//
// Builder Center ya pide ese avance con tu sesión cuando abres tu perfil. Este script reutiliza los mismos
// encabezados que usa la página, dentro de la página: la sesión nunca sale de aquí, no se guarda ni se envía.
// A la extensión solo le pasa {visit: {count, day}, like: {count, day}}, y solo cuando ella lo pide
// (una vez al día y si está conectada al coach).
(() => {
  const API = 'https://api.builder.aws.com/';
  const STREAK = /^activity_badge\.(visitor|like)\.streak\.\d+day$/;
  const origFetch = window.fetch;
  let auth = null;      // {headers, credentials} de una llamada de la propia página
  let wanted = false;   // la extensión pidió sincronizar

  function headersOf(input, init) {
    const h = (init && init.headers) || (input && input.headers);
    if (!h) return null;
    const out = new Headers(h instanceof Headers ? h : Object.entries(h));
    return out.has('builder-session-token') ? out : null;
  }

  window.fetch = function (input, init) {
    try {
      const url = (input && input.url) || String(input);
      if (!auth && url.startsWith(API)) {
        const headers = headersOf(input, init);
        if (headers) {
          auth = { headers, credentials: (init && init.credentials) || (input && input.credentials) || 'include' };
          if (wanted) setTimeout(sync, 1500);
        }
      }
    } catch (e) { /* nunca romper la página */ }
    return origFetch.apply(this, arguments);
  };

  async function sync() {
    if (!auth) return;
    const a = auth;
    wanted = false;
    const streaks = {};
    let next = null;
    try {
      for (let page = 0; page < 8; page++) {
        const headers = new Headers(a.headers);
        if (crypto.randomUUID) headers.set('amz-sdk-invocation-id', crypto.randomUUID());
        const body = { locale: 'en', pageSize: 10 };
        if (next) body.nextToken = next;
        const res = await origFetch(API + 'rms/badges/progress', {
          method: 'POST', headers, credentials: a.credentials, body: JSON.stringify(body),
        });
        if (!res.ok) return;
        const data = await res.json();
        for (const item of data.badgeProgressList || []) {
          const id = (item.baseBadge && item.baseBadge.badgeId) || '';
          if (!STREAK.test(id) || item.status !== 'IN_PROGRESS' || !item.lastEvaluatedAt) continue;
          const metric = id.includes('.visitor.') ? 'visit' : 'like';
          const day = new Date(item.lastEvaluatedAt * 1000).toISOString().slice(0, 10);
          // Varias badges miden la misma racha (45 y 90 días); la de la meta más larga lleva la cuenta completa.
          if (!streaks[metric] || item.progressCount > streaks[metric].count) {
            streaks[metric] = { count: Number(item.progressCount) || 0, day };
          }
        }
        next = data.nextToken;
        if (!next) break;
      }
    } catch (e) {
      return;
    }
    if (Object.keys(streaks).length) window.postMessage({ bbb: 'progress', streaks }, location.origin);
  }

  window.addEventListener('message', (e) => {
    if (e.source !== window || !e.data || e.data.bbb !== 'want-progress') return;
    wanted = true;
    if (auth) sync();
  });
})();
