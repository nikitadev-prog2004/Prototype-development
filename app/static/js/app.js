// Точка входа: маршруты, фильтры, обработка действий.
import { api, date, html, isoDay } from './lib.js';
import { summaryView } from './summary.js';
import { receiptsView, salesView, stockView, syncView } from './tables.js';
import { lotDetails, metricDetails, operationDetails } from './details.js';
import { receiptForm, saleForm, setupForm, submitForm } from './forms.js';

const $ = (id) => document.getElementById(id);
const view = $('view');
const drawer = $('drawer');
const modal = $('modal');
const filterForm = $('filters');

const ROUTES = {
  summary: ['Сводка', (f) => api('dashboard', { params: f }), summaryView],
  sales: ['Продажи', (f) => api('operations', { params: f }), salesView],
  receipts: ['Поступления', (f) => api('receipts', { params: f }), receiptsView],
  stock: ['Остатки', (f) => api('stock', { params: f }), stockView],
  sync: ['Загрузка данных', () => api('sync'), syncView],
};
const FILTERS = ['date_from', 'date_to', 'marketplace_id', 'product_id'];

let refs;
let filters = {};
let renderId = 0;
let toastTimer;

const route = () => (ROUTES[location.hash.slice(1)] ? location.hash.slice(1) : 'summary');

const periodName = (f) => {
  if (f.date_from && f.date_from === f.date_to) return date(f.date_from);
  return [f.date_from && `с ${date(f.date_from)}`, f.date_to && `по ${date(f.date_to)}`].filter(Boolean).join(' ') || 'всё время';
};

// ───── Фильтры: хранятся в адресе, поэтому ссылкой на отчёт можно поделиться ─────
const PRESETS = {
  all: () => ['', ''],
  yesterday: () => [isoDay(-1), isoDay(-1)],
  week: () => [isoDay(-6), isoDay()],
  month: () => [`${isoDay().slice(0, 8)}01`, isoDay()],
};

function readFiltersFromUrl() {
  const params = new URLSearchParams(location.search);
  filters = Object.fromEntries(FILTERS.map((name) => [name, params.get(name) ?? '']));
}

function showFilters() {
  const { elements } = filterForm;
  const fill = (name, all, rows) => {
    elements[name].innerHTML = html`<option value="">${all}</option>${rows.map((r) => html`<option value="${r.id}">${r.name}</option>`)}`;
  };
  fill('marketplace_id', 'Все площадки', refs.marketplaces);
  fill('product_id', 'Все товары', refs.products);
  FILTERS.forEach((name) => { elements[name].value = filters[name]; });
  const preset = Object.entries(PRESETS).find(([, range]) => range().join() === `${filters.date_from},${filters.date_to}`);
  elements.preset.value = preset ? preset[0] : 'custom';
  filterForm.querySelector('[data-action="clear-filters"]').hidden = !FILTERS.some((name) => filters[name]);
}

function applyFilters(next) {
  filters = { ...filters, ...next };
  const query = new URLSearchParams(Object.entries(filters).filter(([, v]) => v)).toString();
  history.replaceState(null, '', `${location.pathname}${query ? `?${query}` : ''}${location.hash}`);
  showFilters();
  refresh();
}

filterForm.addEventListener('submit', (event) => event.preventDefault());
filterForm.addEventListener('change', ({ target }) => {
  if (target.name === 'preset') {
    if (target.value === 'custom') { filterForm.elements.date_from.focus(); return; }
    const [from, to] = PRESETS[target.value]();
    applyFilters({ date_from: from, date_to: to });
  } else {
    applyFilters({ [target.name]: target.value });
  }
});

// ───── Отрисовка ─────
async function refresh() {
  const id = ++renderId;
  const name = route();
  const [title, load, draw] = ROUTES[name];
  document.title = `${title} · EXPIM`;
  filterForm.hidden = name === 'sync';
  document.querySelectorAll('nav a').forEach((a) => {
    if (a.hash === `#${name}`) a.setAttribute('aria-current', 'page');
    else a.removeAttribute('aria-current');
  });
  view.classList.add('loading');
  let content;
  try {
    content = draw(await load(filters), filters);
  } catch (error) {
    content = html`<section class="panel"><h1>Не удалось загрузить данные</h1><p class="empty">${error.message}</p>
      <button type="button" class="btn" data-action="retry">Повторить</button></section>`;
  }
  if (id !== renderId) return; // пока шёл запрос, выбрали другой раздел или фильтр
  view.innerHTML = content;
  view.classList.remove('loading');
}

function toast(message, isError = false) {
  const box = $('toast');
  // Модальное окно перекрывает страницу, поэтому сообщение показываем внутри него
  (modal.open ? modal : drawer.open ? drawer : document.body).append(box);
  box.textContent = message;
  box.classList.toggle('error', isError);
  box.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { box.hidden = true; }, isError ? 9000 : 6000);
}

function closeDialogs() {
  document.body.append($('toast'));
  drawer.close();
  modal.close();
}

function openDrawer(content) {
  drawer.innerHTML = content;
  if (!drawer.open) drawer.showModal();
  drawer.scrollTop = 0;
}

function openForm(content) {
  modal.innerHTML = content;
  modal.showModal();
  setupForm(modal.querySelector('form'));
}

async function changed(message) {
  closeDialogs();
  refs = await api('references');
  showFilters();
  await refresh();
  toast(message);
}

// ───── Действия ─────
const actions = {
  'new-receipt': () => openForm(receiptForm(refs)),
  'new-sale': () => openForm(saleForm(refs)),
  'clear-filters': () => applyFilters(Object.fromEntries(FILTERS.map((name) => [name, '']))),
  close: closeDialogs,
  retry: refresh,

  async drill({ metric, scope }) {
    const { name, unlinked, ...extra } = JSON.parse(scope);
    const data = await api('operations', { params: { ...filters, ...extra } });
    if (unlinked) data.operations = [];
    const names = [
      refs.marketplaces.find((m) => String(m.id) === filters.marketplace_id)?.name,
      refs.products.find((p) => String(p.id) === filters.product_id)?.name,
      name,
    ];
    openDrawer(metricDetails(metric, data, [...new Set(names.filter(Boolean))].join(', '), periodName(filters)));
  },
  async operation({ id }) {
    const { operations } = await api('operations');
    openDrawer(operationDetails(operations.find((op) => op.id === Number(id))));
  },
  async lots({ product }) {
    const stock = await api('stock', { params: { date_to: filters.date_to, product_id: product ?? filters.product_id } });
    openDrawer(lotDetails(stock, filters.date_to ? `на конец ${date(filters.date_to)}` : 'на текущий момент'));
  },
  async 'delete-sale'({ id }) {
    if (!confirm('Удалить продажу? Показатели будут пересчитаны.')) return;
    await api(`sales/${id}`, { method: 'DELETE' });
    await changed('Продажа удалена. Показатели пересчитаны.');
  },
  async 'delete-receipt'({ id }) {
    if (!confirm('Удалить поступление? Себестоимость продаж будет пересчитана.')) return;
    await api(`receipts/${id}`, { method: 'DELETE' });
    await changed('Поступление удалено. Показатели пересчитаны.');
  },
  async sync({ mode }) {
    const { runs } = await api('sync', { method: 'POST', body: { mode } });
    const latest = runs.slice(0, refs.marketplaces.length);
    const count = latest.reduce((sum, r) => sum + r.created + r.updated, 0);
    await changed(count ? `Загружено изменений: ${count}. Показатели пересчитаны.` : 'Новых данных нет, дубли не созданы.');
  },
  async reset() {
    if (!confirm('Вернуть исходные данные задания? Всё, что вы добавили, будет удалено.')) return;
    await api('reset', { method: 'POST' });
    await changed('Исходные данные восстановлены.');
  },
};

document.addEventListener('click', async (event) => {
  if (event.target === drawer) { closeDialogs(); return; } // щелчок по фону
  const button = event.target.closest('[data-action]');
  if (!button || button.disabled) return;
  const isButton = button.matches('button');
  if (isButton) button.disabled = true;
  try {
    await actions[button.dataset.action](button.dataset);
  } catch (error) {
    toast(error.message, true);
  } finally {
    if (isButton) button.disabled = false;
  }
});

modal.addEventListener('submit', async (event) => {
  event.preventDefault();
  const form = event.target;
  const submit = form.querySelector('[type="submit"]');
  const errorBox = form.querySelector('.form-error');
  submit.disabled = true; // двойной щелчок не создаст две продажи
  errorBox.hidden = true;
  try {
    const { message, date: day } = await submitForm(form);
    const outside = (filters.date_from && day < filters.date_from) || (filters.date_to && day > filters.date_to);
    await changed(outside ? `${message} Дата вне выбранного периода.` : message);
  } catch (error) {
    errorBox.textContent = error.message;
    errorBox.hidden = false;
  } finally {
    submit.disabled = false;
  }
});

// ───── Подсказки на графиках ─────
document.addEventListener('pointermove', ({ target, clientX, clientY }) => {
  const tip = $('tooltip');
  const source = target.closest?.('[data-tip]');
  tip.hidden = !source;
  if (!source) return;
  tip.textContent = source.dataset.tip;
  const x = Math.min(clientX + 12, innerWidth - tip.offsetWidth - 8);
  const y = clientY + 18 + tip.offsetHeight > innerHeight ? clientY - tip.offsetHeight - 10 : clientY + 18;
  tip.style.transform = `translate(${Math.max(x, 8)}px, ${y}px)`;
});

window.addEventListener('hashchange', () => { scrollTo(0, 0); refresh(); });

async function start() {
  readFiltersFromUrl();
  try {
    refs = await api('references');
  } catch (error) {
    view.innerHTML = html`<section class="panel"><h1>Не удалось загрузить данные</h1><p class="empty">${error.message}</p></section>`;
    return;
  }
  showFilters();
  await refresh();
}
start();
