// Corre solo en builder.aws.com. No lee artículos, comentarios ni datos de otras personas:
// detecta tres cosas y manda únicamente {task} al coach de tu grupo.
//  - visit: abriste Builder Center con la sesión iniciada (una vez por día UTC)
//  - read:  abriste un artículo (/content/...) y te quedaste al menos 30 s
//  - like:  hiciste clic en un botón de "Me gusta"/"Like"/"Curtir"
(() => {
  const SIGN_IN = /^(sign in|iniciar sesión|entrar|fazer login)$/i;
  const LIKE = /^(like|me gusta|curtir)\b/i;

  const signedIn = () =>
    ![...document.querySelectorAll('header button, header a, [role=banner] button')]
      .some((el) => SIGN_IN.test((el.textContent || el.getAttribute('aria-label') || '').trim()));

  const send = (task) => chrome.runtime.sendMessage({ type: 'checkin', task });

  // Builder Center es una SPA: esperamos a que pinte la cabecera antes de mirar la sesión.
  setTimeout(() => { if (signedIn()) send('visit'); }, 4000);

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
