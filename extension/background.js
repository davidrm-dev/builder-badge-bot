// Habla con el coach de tu grupo y guarda lo que va pasando (qué marcó, a qué hora, qué falló) para que la
// ventana de la extensión y los avisos en Builder Center te lo cuenten. Todo por día UTC, como cuenta AWS.
const utcDay = () => new Date().toISOString().slice(0, 10);
const VERSION = chrome.runtime.getManifest().version;

async function call(body) {
  const { url, token } = await chrome.storage.local.get(['url', 'token']);
  if (!url || !token) return { ok: false, error: 'setup' };
  try {
    const res = await fetch(`${url.replace(/\/$/, '')}/api/checkin`, {
      method: 'POST',
      headers: { 'content-type': 'application/json', authorization: `Bearer ${token}`, 'x-bbb-version': VERSION },
      body: JSON.stringify(body),
    });
    const data = await res.json().catch(() => ({ ok: false, error: `http ${res.status}` }));
    if (!data.ok && !data.error) data.error = `http ${res.status}`;
    return data;
  } catch (e) {
    return { ok: false, error: 'network' };
  }
}

async function remember(data) {
  if (data.ok) {
    await chrome.storage.local.set({ last: data });
    await chrome.storage.local.remove('lastError');
  } else if (data.error !== 'setup') {
    await chrome.storage.local.set({ lastError: { at: new Date().toISOString(), error: data.error } });
  }
  await paintBadge();
}

// El número del ícono: cuántas cosas marcó hoy. "!" si algo falló.
async function paintBadge() {
  const { log = {}, lastError } = await chrome.storage.local.get(['log', 'lastError']);
  const today = log.day === utcDay() ? Object.keys(log.tasks || {}).length : 0;
  chrome.action.setBadgeText({ text: lastError ? '!' : (today ? String(today) : '') });
  chrome.action.setBadgeBackgroundColor({ color: lastError ? '#d93025' : '#3fd0a8' });
}

async function checkin(task) {
  const { log = {} } = await chrome.storage.local.get('log');
  const day = utcDay();
  const todays = log.day === day ? log : { day, tasks: {} };
  if (todays.tasks[task]) return { ok: true, cached: true };
  const data = await call({ task });
  if (data.ok) {
    todays.tasks[task] = new Date().toISOString();
    await chrome.storage.local.set({ log: todays });
    if (task === 'visit') await chrome.storage.local.remove('signedOut');
  }
  await remember(data);
  return data;
}

// Las rachas reales de AWS se mandan como mucho una vez al día y solo si la extensión está conectada.
async function needSync() {
  const { url, token, syncedDay } = await chrome.storage.local.get(['url', 'token', 'syncedDay']);
  return !!(url && token) && syncedDay !== utcDay();
}

async function syncStreaks(badges) {
  const data = await call({ task: 'sync', badges });
  if (data.ok) {
    await chrome.storage.local.set({ syncedDay: utcDay(), aws: data.aws || {}, awsAt: new Date().toISOString() });
    await chrome.storage.local.remove('syncError');
  }
  await remember(data);
  return data;
}

chrome.runtime.onMessage.addListener((msg, _sender, reply) => {
  if (msg.type === 'checkin') { checkin(msg.task).then(reply); return true; }
  if (msg.type === 'need-sync') { needSync().then(reply); return true; }
  if (msg.type === 'sync') { syncStreaks(msg.badges).then(reply); return true; }
  if (msg.type === 'sync-error') {
    chrome.storage.local.set({ syncError: { at: new Date().toISOString(), reason: msg.reason } }).then(() => reply(true));
    return true;
  }
  if (msg.type === 'signed-out') {
    chrome.storage.local.set({ signedOut: { day: utcDay(), at: new Date().toISOString() } }).then(() => reply(true));
    return true;
  }
  return false;
});

chrome.runtime.onStartup.addListener(paintBadge);
chrome.runtime.onInstalled.addListener(paintBadge);
