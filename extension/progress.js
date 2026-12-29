// Corre en la página de Builder Center (mundo MAIN) para leer TU avance en las badges de racha, el mismo que ves
// en tu perfil: "81 de 90 días de visitas", "2 de 4 semanas de encuestas"... Esos números son tus rachas reales en AWS.
//
// Builder Center ya pide ese avance con tu sesión cuando abres una página. Este script reutiliza los mismos
// encabezados que usa la página, dentro de la página: la sesión nunca sale de aquí, no se guarda ni se envía.
// A la extensión solo le pasa [{id de la badge, cuenta, fecha}] de las rachas que llevas a medias, y solo cuando
// ella lo pide (una vez al día y si está conectada al coach). Si no puede, le dice por qué.
(() => {
  const API = 'https://api.builder.aws.com/';
  const STREAK = /^activity_badge\.[a-z.]+\.streak\.[a-z0-9]+$/;
  const origFetch = window.fetch;
  let auth = null;      // {headers, credentials} de una llamada de la propia página
  let wanted = false;   // la extensión pidió sincronizar
  let giveUp = null;

  const report = (data) => window.postMessage({ bbb: 'progress', ...data }, location.origin);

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
    if (!auth || !wanted) return;
    const a = auth;
    wanted = false;
    clearTimeout(giveUp);
    const badges = [];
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
        if (!res.ok) { report({ ok: false, reason: res.status === 401 || res.status === 403 ? 'session' : 'aws' }); return; }
        const data = await res.json();
        for (const item of data.badgeProgressList || []) {
          const id = (item.baseBadge && item.baseBadge.badgeId) || '';
          if (!STREAK.test(id) || item.status !== 'IN_PROGRESS' || !item.lastEvaluatedAt) continue;
          badges.push({
            id, count: Number(item.progressCount) || 0,
            day: new Date(item.lastEvaluatedAt * 1000).toISOString().slice(0, 10),
          });
        }
        next = data.nextToken;
        if (!next) break;
      }
    } catch (e) {
      report({ ok: false, reason: 'aws' });
      return;
    }
    report({ ok: true, badges });
  }

  window.addEventListener('message', (e) => {
    if (e.source !== window || !e.data || e.data.bbb !== 'want-progress') return;
    wanted = true;
    if (auth) { sync(); return; }
    // Sin una llamada con sesión en 20 s, lo más probable es que no hayas iniciado sesión.
    giveUp = setTimeout(() => { if (wanted && !auth) { wanted = false; report({ ok: false, reason: 'session' }); } }, 20000);
  });
})();
