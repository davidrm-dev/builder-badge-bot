// Corre solo en builder.aws.com. No lee artículos, comentarios ni datos de otras personas:
// detecta tres cosas y manda únicamente {task} al coach de tu grupo.
//  - visit: abriste Builder Center con la sesión iniciada (una vez por día UTC)
//  - read:  abriste un artículo (/content/...) y te quedaste al menos 30 s
//  - like:  hiciste clic en un botón de "Me gusta"/"Like"/"Curtir"
(() => {
  const SIGN_IN = /^(sign in|iniciar sesión|entrar|fazer login)$/i;
  const LIKE = /^(like|me gusta|curtir)\b/i;

  // true: hay sesión · false: aparece "Iniciar sesión" · null: la cabecera todavía no pinta, no sabemos.
  const session = () => {
    const els = [...document.querySelectorAll('header button, header a, [role=banner] button')];
    if (els.length < 3) return null;
    return !els.some((el) => SIGN_IN.test((el.textContent || el.getAttribute('aria-label') || '').trim()));
  };
  const signedIn = () => session() === true;

  const send = (task) => chrome.runtime.sendMessage({ type: 'checkin', task });

  // Racha real de AWS: progress.js (en la página) la lee de tu perfil cuando se lo pedimos, una vez al día.
  window.addEventListener('message', (e) => {
    if (e.source !== window || !e.data || e.data.bbb !== 'progress') return;
    chrome.runtime.sendMessage({ type: 'sync', streaks: e.data.streaks });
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
    else if (state === null && ++tries < 5) setTimeout(checkVisit, 3000);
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
