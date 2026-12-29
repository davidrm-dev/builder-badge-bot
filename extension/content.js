// Corre solo en builder.aws.com. No lee artículos, comentarios ni datos de otras personas:
// detecta tres cosas y manda únicamente {task} al coach de tu grupo.
//  - visit: abriste Builder Center con la sesión iniciada (una vez por día UTC)
//  - read:  abriste un artículo (/content/...) y te quedaste al menos 30 s
//  - like:  hiciste clic en un botón de "Me gusta"/"Like"/"Curtir"
// Además pide a progress.js tus rachas de AWS una vez al día, y te avisa con un cartelito lo que marcó.
(() => {
  const SIGN_IN = /^(sign in|iniciar sesión|entrar|fazer login)$/i;
  const LIKE = /^(like|me gusta|curtir)\b/i;
  const DONE = { visit: 'Visita de hoy marcada en el coach.', like: 'Like de hoy marcado.', read: 'Lectura de hoy marcada.' };
  const METRIC = {
    visit: ['Visitas', 'días'], like: ['Likes', 'días'], poll_week: ['Encuesta', 'semanas'],
    article_week: ['Artículo', 'semanas'], wish_vote_week: ['Voto de wish', 'semanas'],
  };

  // ---------- cartelito abajo a la izquierda (se apaga desde la ventana de la extensión)
  let box = null, list = null, hide = null;
  async function toast(text) {
    const { toasts } = await chrome.storage.local.get('toasts');
    if (toasts === false) return;
    if (!box) {
      const host = document.createElement('div');
      host.style.cssText = 'position:fixed;left:16px;bottom:16px;z-index:2147483647';
      const root = host.attachShadow({ mode: 'closed' });
      const style = document.createElement('style');
      style.textContent = `.t{font:14px/1.45 system-ui,sans-serif;color:#f3f3f6;background:#18181f;border:1px solid #2a2a33;
        border-radius:12px;padding:10px 12px 10px 14px;max-width:340px;box-shadow:0 8px 24px rgba(0,0,0,.35)}
        .h{display:flex;justify-content:space-between;align-items:center;gap:12px;font-weight:700;margin-bottom:4px}
        .h span{display:inline-flex;gap:2px}.h i{width:6px;height:6px;border-radius:2px;display:inline-block}
        button{all:unset;cursor:pointer;font-size:18px;line-height:1;padding:2px 6px;border-radius:6px;color:#a7a7b4}
        button:focus-visible{outline:2px solid #2f5bff}ul{margin:0;padding:0;list-style:none}li{padding:2px 0}
        li::before{content:'✓ ';color:#3fd0a8;font-weight:800}li.warn::before{content:'! ';color:#ffcf3a}`;
      const wrap = document.createElement('div');
      wrap.className = 't'; wrap.setAttribute('role', 'status'); wrap.setAttribute('aria-live', 'polite');
      const head = document.createElement('div'); head.className = 'h';
      const title = document.createElement('span');
      ['#2f5bff', '#ff5c9d', '#ffcf3a', '#3fd0a8'].forEach((c) => { const i = document.createElement('i'); i.style.background = c; title.append(i); });
      title.append(document.createTextNode('\u00a0Builder Badge Coach'));
      const close = document.createElement('button'); close.textContent = '×'; close.setAttribute('aria-label', 'Cerrar');
      close.addEventListener('click', () => { host.remove(); box = null; });
      head.append(title, close);
      list = document.createElement('ul');
      wrap.append(head, list); root.append(style, wrap);
      document.documentElement.append(host);
      box = host;
    }
    const li = document.createElement('li');
    if (text.startsWith('!')) { li.className = 'warn'; text = text.slice(1); }
    li.textContent = text;
    list.append(li);
    clearTimeout(hide);
    hide = setTimeout(() => { if (box) { box.remove(); box = null; } }, 9000);
  }

  // Una vez por día: si el perfil no está verificado, que se sepa por qué no sale en los incentivos.
  async function warnUnverified(data) {
    if (!data || data.verified !== false) return;
    const day = new Date().toISOString().slice(0, 10);
    const { warnedDay } = await chrome.storage.local.get('warnedDay');
    if (warnedDay === day) return;
    await chrome.storage.local.set({ warnedDay: day });
    toast('!Tu perfil no está verificado en el coach: no entras en los incentivos del grupo.');
  }

  // true: hay sesión · false: aparece "Iniciar sesión" · null: la cabecera todavía no pinta, no sabemos.
  const session = () => {
    const els = [...document.querySelectorAll('header button, header a, [role=banner] button')];
    if (els.length < 3) return null;
    return !els.some((el) => SIGN_IN.test((el.textContent || el.getAttribute('aria-label') || '').trim()));
  };
  const signedIn = () => session() === true;

  const send = (task) => chrome.runtime.sendMessage({ type: 'checkin', task }).then((data) => {
    if (data && data.ok && data.added) toast(DONE[task]);
    if (data && !data.ok && data.error === 'token') toast('!El código de la extensión ya no sirve. Vuelve a conectarla desde tu página del coach.');
    warnUnverified(data);
  }).catch(() => {});

  // Rachas reales de AWS: progress.js (en la página) las lee de tu perfil cuando se lo pedimos, una vez al día.
  window.addEventListener('message', (e) => {
    if (e.source !== window || !e.data || e.data.bbb !== 'progress') return;
    if (!e.data.ok) { chrome.runtime.sendMessage({ type: 'sync-error', reason: e.data.reason }).catch(() => {}); return; }
    chrome.runtime.sendMessage({ type: 'sync', badges: e.data.badges }).then((data) => {
      if (!data || !data.ok) return;
      const parts = Object.entries(data.aws || {}).filter(([m]) => METRIC[m])
        .map(([m, n]) => `${METRIC[m][0]} ${n} ${METRIC[m][1]}`);
      toast(parts.length ? `Rachas leídas de AWS: ${parts.join(' · ')}.` : 'Rachas leídas de AWS.');
      warnUnverified(data);
    }).catch(() => {});
  });
  chrome.runtime.sendMessage({ type: 'need-sync' }).then((need) => {
    if (need) window.postMessage({ bbb: 'want-progress' }, location.origin);
  }).catch(() => {});

  // Builder Center es una SPA: esperamos a que pinte la cabecera. Ante la duda no marcamos nada,
  // porque una visita marcada que AWS no contó le haría creer al estudiante que su racha está a salvo.
  let tries = 0;
  const checkVisit = () => {
    const state = session();
    if (state === true) send('visit');
    else if (state === false) chrome.runtime.sendMessage({ type: 'signed-out' }).catch(() => {});
    else if (++tries < 5) setTimeout(checkVisit, 3000);
  };
  setTimeout(checkVisit, 4000);

  let readTimer = null;
  const watchRead = () => {
    clearTimeout(readTimer);
    if (location.pathname.startsWith('/content/')) readTimer = setTimeout(() => signedIn() && send('read'), 30000);
  };
  watchRead();
  let last = location.pathname;
  new MutationObserver(() => { if (location.pathname !== last) { last = location.pathname; watchRead(); } })
    .observe(document.body, { childList: true, subtree: true });

  document.addEventListener('click', (e) => {
    const btn = e.target.closest('button');
    if (!btn) return;
    const label = (btn.getAttribute('aria-label') || '').trim();
    if (LIKE.test(label) && btn.getAttribute('aria-pressed') !== 'true') setTimeout(() => signedIn() && send('like'), 800);
  }, true);
})();
