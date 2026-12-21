// Guarda qué se marcó hoy (día UTC, como cuenta AWS) para no repetir llamadas.
const utcDay = () => new Date().toISOString().slice(0, 10);

async function checkin(task) {
  const { url, token, sent = {} } = await chrome.storage.local.get(['url', 'token', 'sent']);
  if (!url || !token) return { ok: false, error: 'setup' };
  const key = `${utcDay()}:${task}`;
  if (sent[key]) return { ok: true, cached: true };
  const res = await fetch(`${url.replace(/\/$/, '')}/api/checkin`, {
    method: 'POST',
    headers: { 'content-type': 'application/json', authorization: `Bearer ${token}` },
    body: JSON.stringify({ task }),
  });
  const data = await res.json().catch(() => ({ ok: false }));
  if (data.ok) {
    const keep = Object.fromEntries(Object.entries(sent).filter(([k]) => k.startsWith(utcDay())));
    keep[key] = true;
    await chrome.storage.local.set({ sent: keep, last: data });
    chrome.action.setBadgeText({ text: String(Object.keys(keep).length) });
    chrome.action.setBadgeBackgroundColor({ color: '#3fd0a8' });
  }
  return data;
}

// La racha real de AWS se manda como mucho una vez al día y solo si la extensión está conectada.
async function needSync() {
  const { url, token, syncedDay } = await chrome.storage.local.get(['url', 'token', 'syncedDay']);
  return !!(url && token) && syncedDay !== utcDay();
}

async function syncStreaks(streaks) {
  const { url, token } = await chrome.storage.local.get(['url', 'token']);
  if (!url || !token || !streaks) return { ok: false };
  const res = await fetch(`${url.replace(/\/$/, '')}/api/checkin`, {
    method: 'POST',
    headers: { 'content-type': 'application/json', authorization: `Bearer ${token}` },
    body: JSON.stringify({ task: 'sync', streaks }),
  });
  const data = await res.json().catch(() => ({ ok: false }));
  if (data.ok) await chrome.storage.local.set({ syncedDay: utcDay(), last: data, aws: streaks });
  return data;
}

chrome.runtime.onMessage.addListener((msg, _sender, reply) => {
  if (msg.type === 'checkin') { checkin(msg.task).then(reply); return true; }
  if (msg.type === 'need-sync') { needSync().then(reply); return true; }
  if (msg.type === 'sync') { syncStreaks(msg.streaks).then(reply); return true; }
  return false;
});
