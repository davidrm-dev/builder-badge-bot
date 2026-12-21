const $ = (id) => document.getElementById(id);
const LABELS = { visit: 'Visita', read: 'Lectura', like: 'Like' };

function cutoffText() {
  const end = new Date(); end.setUTCHours(24, 0, 0, 0);
  const t = end.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
  return `Tu día de racha cierra a las ${t} (AWS cuenta en UTC).`;
}

async function render() {
  const { url, token, last, aws } = await chrome.storage.local.get(['url', 'token', 'last', 'aws']);
  $('setup').hidden = !!(url && token);
  $('status').hidden = !(url && token);
  if (!(url && token)) return;
  $('count').textContent = last?.count ?? '–';
  // Pasadas las 21 de los premios, se muestran aparte (hay más badges que esas 21).
  if (last?.count > 21) $('of').textContent = `badges: las 21 de los premios y ${last.count - 21} más`;
  $('cutoff').textContent = cutoffText();
  if (aws && (aws.visit || aws.like)) {
    const parts = [];
    if (aws.visit) parts.push(`${aws.visit.count} días de visitas`);
    if (aws.like) parts.push(`${aws.like.count} de likes`);
    $('aws').textContent = `Tu racha en AWS: ${parts.join(' y ')}.`;
    $('aws').hidden = false;
  }
  const today = last?.today || {};
  $('today').replaceChildren(...Object.keys(LABELS).filter((k) => k in today || !last).map((k) => {
    const li = document.createElement('li');
    li.append(LABELS[k], document.createTextNode(today[k] ? '✓' : '—'));
    return li;
  }));
}

$('save').addEventListener('click', async () => {
  const url = $('url').value.trim();
  // La URL de tu coach en AWS, o el coach local de scripts/local.py para probar.
  const ok = /^https:\/\/[a-z0-9]+\.lambda-url\.[a-z0-9-]+\.on\.aws\/?$/.test(url)
    || /^http:\/\/(localhost|127\.0\.0\.1):\d{2,5}\/?$/.test(url);
  if (!ok) { $('url').focus(); return; }
  // localhost no viene en los permisos de la extensión publicada: se pide solo a quien lo usa para probar.
  if (url.startsWith('http://')) {
    const host = new URL(url).hostname;
    const granted = await chrome.permissions.request({ origins: [`http://${host}/*`] });
    if (!granted) { $('url').focus(); return; }
  }
  await chrome.storage.local.set({ url, token: $('token').value.trim() });
  render();
});
$('reset').addEventListener('click', async () => { await chrome.storage.local.remove(['token', 'last']); render(); });
render();
