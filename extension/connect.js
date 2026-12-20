// Conecta la extensión desde la página "Mi avance" del coach, con un clic del estudiante.
// Solo acepta la dirección de la misma página: otra página no puede mandar las marcas a otro lado.
// Chrome no acepta un comodín en medio del dominio, así que el manifiesto cubre *.on.aws y aquí se filtra.
const IS_COACH = /^[a-z0-9]+\.lambda-url\.[a-z0-9-]+\.on\.aws$/.test(location.hostname);
if (IS_COACH) document.documentElement.dataset.bbbExt = '1';

function connectButton() { return document.getElementById('bbb-connect'); }

async function markIfConnected() {
  const b = connectButton();
  if (!b || !IS_COACH) return;
  const { url, token } = await chrome.storage.local.get(['url', 'token']);
  if (url && url.replace(/\/+$/, '') === location.origin && token === b.dataset.token) {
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
  await chrome.storage.local.set({ url, token });
  await chrome.storage.local.remove('last');
  document.documentElement.dataset.bbbConnected = '1';
  document.dispatchEvent(new CustomEvent('bbb-connected'));
});

markIfConnected();
