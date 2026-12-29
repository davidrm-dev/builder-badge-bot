const $ = (id) => document.getElementById(id);
const LABELS = { visit: 'Visita', read: 'Lectura', like: 'Like' };
const WEEK = { poll_week: 'Encuesta destacada', article_week: 'Artículo', wish_vote_week: 'Voto de wish' };
const METRIC = {
  visit: ['Visitas', 'días'], like: ['Likes', 'días'], poll_week: ['Encuesta semanal', 'semanas'],
  article_week: ['Artículo semanal', 'semanas'], wish_vote_week: ['Voto de wish', 'semanas'],
};
const utcDay = () => new Date().toISOString().slice(0, 10);
const time = (iso) => new Date(iso).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
const when = (iso) => {
  const d = new Date(iso);
  return d.toDateString() === new Date().toDateString() ? `hoy a las ${time(iso)}` : `el ${d.toLocaleDateString()} a las ${time(iso)}`;
};

function cutoffText() {
  const end = new Date(); end.setUTCHours(24, 0, 0, 0);
  const t = end.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
  return `Tu día de racha cierra a las ${t} (AWS cuenta en UTC).`;
}

function row(label, value, done) {
  const li = document.createElement('li');
  const v = document.createElement('span');
  v.className = done ? 'v' : 'v no';
  v.textContent = value;
  li.append(document.createTextNode(label), v);
  return li;
}

function alert(text, bad) {
  const p = document.createElement('p');
  p.className = bad ? 'alert bad' : 'alert';
  p.textContent = text;
  $('alerts').append(p);
}

async function render() {
  const s = await chrome.storage.local.get(
    ['url', 'token', 'last', 'aws', 'awsAt', 'log', 'lastError', 'syncError', 'signedOut', 'toasts', 'syncedDay']);
  const connected = !!(s.url && s.token);
  $('setup').hidden = connected;
  $('status').hidden = !connected;
  if (!connected) return;
  const last = s.last || {};
  $('count').textContent = last.count ?? '–';
  // Pasadas las 21 de los premios, se muestran aparte (hay más badges que esas 21).
  if (last.count > 21) $('of').textContent = `badges: las 21 de los premios y ${last.count - 21} más`;

  // Lo que hay que saber primero: qué falló o qué te deja por fuera.
  $('alerts').replaceChildren();
  if (s.lastError?.error === 'token') alert('El código ya no sirve (lo cambiaste o te diste de baja). Vuelve a conectar desde tu página del coach.', true);
  else if (s.lastError) alert(`No pude hablar con el coach (${s.lastError.error}) ${when(s.lastError.at)}. Lo intento otra vez cuando abras Builder Center.`, true);
  const today = utcDay();
  const log = s.log?.day === today ? s.log.tasks || {} : {};
  if (s.signedOut?.day === today && !log.visit) alert('Abriste Builder Center sin sesión iniciada, así que no marqué la visita. Inicia sesión y recarga la página.');
  if (s.syncError && s.syncedDay !== today) {
    alert(s.syncError.reason === 'session'
      ? 'No pude leer tus rachas de AWS: parece que no tenías la sesión iniciada. Lo intento otra vez al abrir Builder Center.'
      : 'AWS no me dejó leer tus rachas esta vez. Lo intento otra vez al abrir Builder Center.');
  }
  if (last.verified === false) alert('Tu perfil no está verificado: no entras en los incentivos del grupo. Hazlo desde tu página del coach.');

  // Hoy: lo que marcó la extensión (con la hora) o el coach por otro lado.
  const daily = last.today || {};
  const tasks = Object.keys(LABELS).filter((k) => k in daily || log[k]);
  $('today').replaceChildren(...(tasks.length ? tasks : ['visit', 'like']).map((k) => {
    if (log[k]) return row(LABELS[k], `✓ ${time(log[k])}`, true);
    if (daily[k]) return row(LABELS[k], '✓ marcada en el coach', true);
    return row(LABELS[k], 'pendiente', false);
  }));
  const week = Object.entries(last.week || {}).filter(([k]) => WEEK[k]);
  $('week-h').hidden = !week.length;
  $('week').replaceChildren(...week.map(([k, done]) => row(WEEK[k], done ? '✓' : 'pendiente', done)));

  // Rachas leídas de AWS.
  const aws = Object.entries(s.aws || {}).filter(([m]) => METRIC[m]);
  $('aws').replaceChildren(...aws.map(([m, n]) => row(METRIC[m][0], `${n} ${METRIC[m][1]}`, true)));
  $('aws-when').textContent = s.awsAt
    ? `Leídas de tu perfil de AWS ${when(s.awsAt)}. Las leo una vez al día.`
    : 'Aún no las he leído. Lo hago sola cuando abres Builder Center con tu sesión iniciada.';
  $('cutoff').textContent = cutoffText();
  $('toasts').checked = s.toasts !== false;
  $('where').textContent = `Conectada a ${new URL(s.url).host.split('.')[0]}… · versión ${chrome.runtime.getManifest().version}`;
}

// Abre Builder Center para leer otra vez las rachas (con la sesión de esa página, como siempre).
$('pull').addEventListener('click', async () => {
  await chrome.storage.local.remove(['syncedDay', 'syncError']);
  await chrome.tabs.create({ url: 'https://builder.aws.com/' });
});

$('toasts').addEventListener('change', (e) => chrome.storage.local.set({ toasts: e.target.checked }));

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
  await chrome.storage.local.remove(['last', 'lastError', 'syncError', 'syncedDay', 'aws', 'awsAt', 'log']);
  await chrome.storage.local.set({ url, token: $('token').value.trim() });
  render();
});
$('reset').addEventListener('click', async () => {
  await chrome.storage.local.remove(['token', 'last', 'lastError', 'syncedDay', 'aws', 'awsAt']);
  render();
});
chrome.storage.onChanged.addListener(render);
render();
