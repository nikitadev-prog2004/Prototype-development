// Формы добавления поступления и продажи.
import { api, html, isoDay, pcs, rub, toKop } from './lib.js';

const COMMISSION_RATE = 0.1; // во всех трёх продажах задания комиссия равна 10 % выручки

const options = (rows) => rows.map((r) => html`<option value="${r.id}">${r.name}</option>`);
const field = (label, control, hint) => html`<label>${label}${control}${hint && html`<small>${hint}</small>`}</label>`;
const amount = (name, required) => html`<input name="${name}" inputmode="decimal" autocomplete="off" placeholder="0" ${required && html`required`}>`;
const quantity = html`<input name="quantity" type="number" min="1" max="1000000" step="1" value="1" required>`;

const form = (kind, title, body, submit) => html`<form method="dialog" data-form="${kind}" novalidate>
  <header><h2 id="modal-title">${title}</h2><button type="button" class="close" data-action="close" aria-label="Закрыть">×</button></header>
  <div class="fields">${body}</div>
  <p class="form-error" role="alert" hidden></p>
  <footer><button type="button" class="btn" data-action="close">Отмена</button><button class="btn primary" type="submit">${submit}</button></footer></form>`;

export const receiptForm = (refs) => form('receipt', 'Новое поступление', html`
  ${field('Товар', html`<select name="product_id">${options(refs.products)}<option value="new">+ Новый товар</option></select>`)}
  <div data-new-product hidden>${field('Название нового товара', html`<input name="new_product_name" maxlength="100" autocomplete="off">`)}</div>
  ${field('Дата', html`<input type="date" name="date" value="${isoDay()}" required>`, 'Дата задним числом пересчитает последующие продажи.')}
  <div class="pair">${field('Количество, шт.', quantity)}${field('Цена закупки за единицу, ₽', amount('unit_cost', true))}</div>`, 'Добавить поступление');

export const saleForm = (refs) => form('sale', 'Новая продажа', html`
  <div class="pair">${field('Площадка', html`<select name="marketplace_id">${options(refs.marketplaces)}</select>`)}
    ${field('Товар', html`<select name="product_id">${options(refs.products)}</select>`)}</div>
  ${field('Дата', html`<input type="date" name="date" value="${isoDay()}" required>`, html`<span data-available></span>`)}
  <div class="pair">${field('Количество, шт.', quantity)}${field('Цена продажи за единицу, ₽', amount('unit_price', true))}</div>
  <fieldset><legend>Расходы на всю продажу, ₽</legend><div class="triple">
    ${field('Комиссия', amount('commission'))}${field('Логистика', amount('logistics'))}${field('Реклама', amount('ads'))}</div>
    <small>Комиссия подставляется как 10 % выручки, по образцу данных задания. Её можно изменить.</small></fieldset>`, 'Добавить продажу');

async function showAvailable(element) {
  const target = element.querySelector('[data-available]');
  const { date, product_id: productId } = element.elements;
  if (!target || !date.value) return;
  const request = `${productId.value}|${date.value}`;
  target.dataset.request = request;
  try {
    const stock = await api('stock', { params: { product_id: productId.value, date_to: date.value } });
    if (target.dataset.request === request) target.textContent = `Остаток на конец этого дня: ${pcs(stock.quantity)}`;
  } catch {
    target.textContent = '';
  }
}

export function setupForm(element) {
  const { elements } = element;
  if (element.dataset.form === 'receipt') {
    elements.product_id.addEventListener('change', () => {
      const isNew = elements.product_id.value === 'new';
      element.querySelector('[data-new-product]').hidden = !isNew;
      if (isNew) elements.new_product_name.focus();
    });
    return;
  }
  let edited = false;
  elements.commission.addEventListener('input', () => { edited = true; });
  const suggest = () => {
    const price = toKop(elements.unit_price.value);
    if (edited || price === null) return;
    const kop = Math.round(price * Number(elements.quantity.value) * COMMISSION_RATE);
    elements.commission.value = kop ? (kop / 100).toFixed(kop % 100 ? 2 : 0).replace('.', ',') : '';
  };
  elements.unit_price.addEventListener('input', suggest);
  elements.quantity.addEventListener('input', suggest);
  elements.product_id.addEventListener('change', () => showAvailable(element));
  elements.date.addEventListener('change', () => showAvailable(element));
  showAvailable(element);
}

/** Проверяет поля и сохраняет. Возвращает { message, date } или бросает понятную ошибку. */
export async function submitForm(element) {
  const { elements } = element;
  const fail = (name, message) => {
    elements[name].focus();
    throw new Error(message);
  };
  const money = (name, label, required) => {
    const kop = toKop(elements[name].value);
    if (kop === null) fail(name, `${label}: введите сумму, например 1500 или 1500,50`);
    if (required && elements[name].value.trim() === '') fail(name, `${label}: укажите сумму`);
    return kop;
  };
  const count = Number(elements.quantity.value);
  if (!elements.date.value) fail('date', 'Укажите дату');
  if (!Number.isInteger(count) || count < 1) fail('quantity', 'Количество должно быть целым числом от 1');
  const base = { date: elements.date.value, quantity: count };

  if (element.dataset.form === 'receipt') {
    const isNew = elements.product_id.value === 'new';
    const name = elements.new_product_name.value.trim();
    if (isNew && !name) fail('new_product_name', 'Укажите название нового товара');
    const body = { ...base, unit_cost: money('unit_cost', 'Цена закупки', true) };
    if (isNew) body.new_product_name = name;
    else body.product_id = Number(elements.product_id.value);
    await api('receipts', { method: 'POST', body });
    return { message: `Поступление добавлено: ${pcs(count)} на ${rub(count * body.unit_cost)}. Показатели пересчитаны.`, date: base.date };
  }
  const sale = await api('sales', {
    method: 'POST',
    body: {
      ...base,
      product_id: Number(elements.product_id.value),
      marketplace_id: Number(elements.marketplace_id.value),
      unit_price: money('unit_price', 'Цена продажи', true),
      expenses: { commission: money('commission', 'Комиссия'), logistics: money('logistics', 'Логистика'), ads: money('ads', 'Реклама') },
    },
  });
  return { message: `Продажа добавлена. Себестоимость по FIFO ${rub(sale.cogs)}, прибыль ${rub(sale.profit)}.`, date: base.date };
}
