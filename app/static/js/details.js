// Расшифровка показателей: из каких операций и партий сложилась сумма.
import { date, html, pcs, pct, rub, share } from './lib.js';
import { METRICS } from './summary.js';

export const opName = (op) => (op.op_type === 'sale' ? 'Продажа' : 'Возврат');
const signed = (n) => String(n).replace('-', '−');

const FORMULA = {
  revenue: (op) => html`${op.op_type === 'return' && '−'}${op.quantity} × ${rub(op.unit_price)}`,
  cogs: (op) => html`${op.allocations.map((a) => html`<span>${signed(a.quantity)} × ${rub(a.unit_cost)}, партия от ${date(a.receipt_date)}</span>`)}
    ${op.uncovered_qty > 0 && html`<span class="warn">${pcs(op.uncovered_qty)} без партии закупки</span>`}`,
  expenses: (op) => op.expense_items.map((e) => html`<span>${e.name.toLowerCase()} ${rub(e.amount)}</span>`),
  profit: (op) => html`<span>выручка ${rub(op.revenue)}</span><span>себестоимость ${rub(op.cogs)}</span><span>расходы ${rub(op.expenses)}</span>`,
};

const HINT = {
  revenue: 'Количество × цена продажи. Возвраты вычитаются.',
  cogs: 'По FIFO первыми списываются самые ранние партии, общие для всех площадок.',
  expenses: 'Комиссия, логистика и реклама, относящиеся к продажам.',
  profit: 'Выручка − себестоимость − расходы площадок.',
};

const shell = (title, subtitle, body) => html`<header><div><h2 id="drawer-title">${title}</h2><p>${subtitle}</p></div>
  <button type="button" class="close" data-action="close" aria-label="Закрыть">×</button></header>${body}`;

export function metricDetails(metric, data, scopeName, period) {
  const unlinked = metric === 'expenses' || metric === 'profit' ? data.unlinked_expenses : [];
  const sign = metric === 'profit' ? -1 : 1;
  const total = data.operations.reduce((s, op) => s + op[metric], 0) + unlinked.reduce((s, e) => s + sign * e.amount, 0);
  return shell(METRICS[metric], [scopeName, period].filter(Boolean).join(', '), html`
    <p class="figure">${rub(total)}</p><p class="note">${HINT[metric]}</p>
    <ul class="lines">
      ${data.operations.map((op) => html`<li><button type="button" data-action="operation" data-id="${op.id}">
        <span class="line-title">${opName(op)} ${date(op.op_date)}, ${op.marketplace}, ${op.product}</span>
        <b>${rub(op[metric])}</b><span class="formula">${FORMULA[metric](op)}</span></button></li>`)}
      ${unlinked.map((e) => html`<li><div><span class="line-title">${e.name} ${date(e.date)}${e.marketplace && `, ${e.marketplace}`}</span>
        <b>${rub(sign * e.amount)}</b><span class="formula">расход без привязки к продаже</span></div></li>`)}
    </ul>
    <p class="total"><span>Итого, операций: ${data.operations.length + unlinked.length}</span><b>${rub(total)}</b></p>`);
}

export function operationDetails(op) {
  return shell(`${opName(op)} ${date(op.op_date)}`, `${op.marketplace}, ${op.product}, ${pcs(op.quantity)}`, html`
    <table class="calc"><tbody>
      <tr><th scope="row">Выручка<span class="formula">${FORMULA.revenue(op)}</span></th><td class="r">${rub(op.revenue)}</td></tr>
      ${op.allocations.map((a) => html`<tr><th scope="row">Себестоимость: партия от ${date(a.receipt_date)}
        <span class="formula">${signed(a.quantity)} × ${rub(a.unit_cost)}</span></th><td class="r">${rub(-a.quantity * a.unit_cost)}</td></tr>`)}
      ${op.expense_items.map((e) => html`<tr><th scope="row">${e.name}</th><td class="r">${rub(-e.amount)}</td></tr>`)}
    </tbody><tfoot><tr><th scope="row">Прибыль</th><td class="r">${rub(op.profit)}</td></tr></tfoot></table>
    <p class="note">Маржинальность ${pct(share(op.profit, op.revenue))}.
      ${op.op_type === 'return' && html`Возврат к продаже от ${date(op.original_date)}: товар вернулся в свою партию по цене закупки.`}
      ${op.source === 'api' ? html`Загружено с площадки, номер ${op.external_id}.` : 'Внесено вручную.'}</p>
    ${op.uncovered_qty > 0 && html`<p class="alert">Для ${pcs(op.uncovered_qty)} нет партии закупки с датой не позже ${date(op.op_date)}. Прибыль по этой операции завышена.</p>`}
    ${op.source === 'manual' && html`<button type="button" class="btn danger" data-action="delete-sale" data-id="${op.id}">Удалить продажу</button>`}`);
}

export function lotDetails(stock, period) {
  const lots = stock.products.flatMap((p) => p.lots).filter((lot) => lot.remaining > 0);
  return shell('Деньги в товарных остатках', period, html`
    <p class="figure">${rub(stock.value)}</p><p class="note">Остаток каждой партии × её цена закупки.</p>
    <ul class="lines">${lots.map((lot) => html`<li><div><span class="line-title">${lot.product}, партия от ${date(lot.receipt_date)}</span>
      <b>${rub(lot.value)}</b><span class="formula">${lot.remaining} из ${lot.received} шт. × ${rub(lot.unit_cost)}</span></div></li>`)}</ul>
    <p class="total"><span>Итого, партий с остатком: ${lots.length}</span><b>${rub(stock.value)}</b></p>`);
}
