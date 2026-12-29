// Conecta la extensión desde la página "Mi avance" del coach, con un clic del estudiante.
// Solo acepta la dirección de la misma página: otra página no puede mandar las marcas a otro lado.
// Chrome no acepta un comodín en medio del dominio, así que el manifiesto cubre *.on.aws y aquí se filtra.
const IS_COACH = /^[a-z0-9]+\.lambda-url\.[a-z0-9-]+\.on\.aws$/.test(location.hostname);
if (IS_COACH) document.documentElement.dataset.bbbExt = '1';

function connectButton() { return document.getElementById('bbb-connect'); }

// De quién es el código y qué número de código es. El texto cambia en cada carga porque lleva su vencimiento.
function who(token) {
  try {
    const p = JSON.parse(atob(String(token).split('.')[0].replace(/-/g, '+').replace(/_/g, '/')));
    return p.a === 'ext' && p.s ? `${p.s}:${p.v}` : '';
  } catch (e) { return ''; }
}

async function markIfConnected() {
  const b = connectButton();
  if (!b || !IS_COACH) return;
  const { url, token } = await chrome.storage.local.get(['url', 'token']);
  if (url && url.replace(/\/+$/, '') === location.origin && who(token) && who(token) === who(b.dataset.token)) {
    await chrome.storage.local.set({ token: b.dataset.token });  // el mismo código, con el vencimiento al día
    document.documentElement.dataset.bbbConnected = '1';
    document.dispatchEvent(new CustomEvent('bbb-connected'));
  }
}

document.addEventListener('click', async (e) => {
  const b = e.target.closest && e.target.closest('#bbb-connect');
  if (!IS_COACH || !b || !e.isTrusted) return;
  const url = (b.dataset.url || '').replace(/\/+$/, '');
  const token = b.dataset.token || '';
  if (url !== location.origin || !token) return;
  // Conexión nueva: se olvida lo del día para volver a mandar las marcas y leer las rachas de AWS hoy mismo.
  await chrome.storage.local.remove(['last', 'lastError', 'syncError', 'syncedDay', 'aws', 'awsAt', 'log']);
  await chrome.storage.local.set({ url, token });
  document.documentElement.dataset.bbbConnected = '1';
  document.dispatchEvent(new CustomEvent('bbb-connected'));
});

// "Traer mis días de AWS": el enlace abre Builder Center; aquí solo se permite otra lectura hoy.
document.addEventListener('click', (e) => {
  if (IS_COACH && e.isTrusted && e.target.closest && e.target.closest('#bbb-pull')) chrome.storage.local.remove('syncedDay');
});

markIfConnected();
