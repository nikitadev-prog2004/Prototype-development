// Общие помощники: безопасный HTML, форматирование, запросы к API.

const ESCAPE = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };

class Html {
  constructor(text) { this.text = text; }
  toString() { return this.text; }
}

const render = (value) => {
  if (value === null || value === undefined || value === false) return '';
  if (Array.isArray(value)) return value.map(render).join('');
  return value instanceof Html ? value.text : String(value).replace(/[&<>"']/g, (c) => ESCAPE[c]);
};

/** Шаблон HTML: любые подставленные значения экранируются. */
export const html = (parts, ...values) =>
  new Html(parts.reduce((out, part, i) => out + render(values[i - 1]) + part));

const money = new Intl.NumberFormat('ru-RU', { minimumFractionDigits: 0, maximumFractionDigits: 2 });
const percent = new Intl.NumberFormat('ru-RU', { minimumFractionDigits: 1, maximumFractionDigits: 1 });

/** Копейки -> «1 610 ₽» */
export const rub = (kop) => {
  const options = kop % 100 ? new Intl.NumberFormat('ru-RU', { minimumFractionDigits: 2 }) : money;
  return `${options.format(kop / 100).replace('-', '−')} ₽`;
};
export const pct = (value) => (value === null ? '—' : `${percent.format(value).replace('-', '−')} %`);
export const share = (part, whole) => (whole > 0 ? (100 * part) / whole : null);
export const pcs = (n) => `${String(n).replace('-', '−')} шт.`;
export const date = (iso) => iso.split('-').reverse().join('.');
export const shortDate = (iso) => date(iso).slice(0, 5);

export const plural = (n, one, few, many) => {
  const mod10 = n % 10;
  const mod100 = n % 100;
  if (mod10 === 1 && mod100 !== 11) return one;
  return mod10 >= 2 && mod10 <= 4 && (mod100 < 12 || mod100 > 14) ? few : many;
};

/** «1 500,50» -> 150050 копеек; null, если это не сумма */
export const toKop = (text) => {
  const clean = String(text).replace(/[\s\u00a0₽]/g, '').replace(',', '.');
  if (clean === '') return 0;
  if (!/^\d+(\.\d{1,2})?$/.test(clean)) return null;
  const [whole, fraction = ''] = clean.split('.');
  return Number(whole) * 100 + Number(fraction.padEnd(2, '0'));
};

/** Местная дата, а не UTC: иначе ночью «сегодня» отстаёт на день */
export const isoDay = (offset = 0) => {
  const d = new Date();
  d.setDate(d.getDate() + offset);
  return [d.getFullYear(), d.getMonth() + 1, d.getDate()].map((n) => String(n).padStart(2, '0')).join('-');
};

export async function api(path, { method = 'GET', body, params } = {}) {
  const query = new URLSearchParams(Object.entries(params ?? {}).filter(([, v]) => v)).toString();
  let response;
  try {
    response = await fetch(`/api/${path}${query ? `?${query}` : ''}`, {
      method,
      headers: body ? { 'Content-Type': 'application/json' } : {},
      body: body ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new Error('Сервер не отвечает. Проверьте, что приложение запущено.');
  }
  if (response.status === 204) return null;
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = data?.detail;
    throw new Error(typeof detail === 'string' ? detail : 'Проверьте заполнение полей: сервер не принял данные.');
  }
  return data;
}
