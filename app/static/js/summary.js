// Сводка: пять вопросов собственника на одном экране.
import { html, pct, pcs, rub, share, shortDate } from './lib.js';

export const METRICS = { revenue: 'Выручка', cogs: 'Себестоимость', expenses: 'Расходы площадок', profit: 'Прибыль' };
const TYPE_ORDER = ['commission', 'logistics', 'ads', 'storage', 'other'];

/** Число, по нажатию на которое открывается список операций, из которых оно сложилось. */
export const drill = (metric, value, scope = {}) => html`<button type="button" class="num" data-action="drill"
  data-metric="${metric}" data-scope="${JSON.stringify(scope)}" title="Показать операции">${rub(value)}</button>`;

const sum = (rows, pick) => rows.reduce((total, row) => total + pick(row), 0);
const best = (rows, pick) => rows.reduce((a, b) => (pick(b) > pick(a) ? b : a));

/** Выводы строятся по правилам из тех же цифр, без ИИ: их можно проверить. */
function insights(d) {
  const out = [];
  const products = d.by_product.filter((p) => p.revenue > 0);
  if (products.length) {
    const top = best(products, (p) => p.profit);
    const lean = best(products, (p) => p.margin_pct);
    if (top.profit > 0) {
      out.push(html`<b>${top.name}</b> принёс больше всего прибыли: ${rub(top.profit)} при маржинальности ${pct(top.margin_pct)}.${
        lean.key !== top.key ? html` Выгоднее всего продаётся <b>${lean.name}</b>: ${pct(lean.margin_pct)}.` : ''}`);
    }
    const losing = products.filter((p) => p.profit < 0);
    if (losing.length) out.push(html`В убыток продаётся: <b>${losing.map((p) => `${p.name} (${rub(p.profit)})`).join(', ')}</b>.`);
  }
  const minus = d.by_marketplace.filter((m) => m.profit < 0);
  if (minus.length) out.push(html`В минусе за период: <b>${minus.map((m) => `${m.name} (${rub(m.profit)})`).join(', ')}</b>.`);
  const places = d.by_marketplace.filter((m) => m.revenue > 0);
  if (places.length > 1) {
    const costly = best(places, (m) => m.expenses);
    const heavy = best(places, (m) => m.expenses / m.revenue);
    out.push(costly.key === heavy.key
      ? html`Самые высокие расходы у <b>${costly.name}</b>: ${rub(costly.expenses)}, это ${pct(share(costly.expenses, costly.revenue))} выручки площадки.`
      : html`В рублях больше всего расходов у <b>${costly.name}</b>: ${rub(costly.expenses)}. Но доля расходов в выручке выше у <b>${heavy.name}</b>: ${
        pct(share(heavy.expenses, heavy.revenue))} против ${pct(share(costly.expenses, costly.revenue))}.`);
  }
  const top = d.stock.products[0];
  if (top?.value > 0) {
    out.push(html`В остатках лежит ${rub(d.stock.value)}, больше всего в товаре <b>${top.product}</b>: ${rub(top.value)}.`);
  }
  return out;
}

function result(t) {
  const parts = [['cogs', t.cogs], ['expenses', t.expenses], ['profit', t.profit]];
  const drawable = t.revenue > 0 && parts.every(([, value]) => value >= 0);
  return html`<section class="result" aria-labelledby="h-result">
    <div class="hero">
      <h1 id="h-result">Прибыль за период</h1>
      <div class="hero-value ${t.profit < 0 && 'negative'}">${drill('profit', t.profit)}</div>
      <p>Маржинальность <b>${pct(t.margin_pct)}</b>, продано ${pcs(t.units)}</p>
    </div>
    <div class="equation">
      <dl>
        <div><dt>Выручка</dt><dd>${drill('revenue', t.revenue)}</dd></div>
        <div class="minus"><dt><i class="key cogs"></i>Себестоимость</dt><dd>${drill('cogs', t.cogs)}</dd></div>
        <div class="minus"><dt><i class="key expenses"></i>Расходы площадок</dt><dd>${drill('expenses', t.expenses)}</dd></div>
        <div class="equals"><dt><i class="key profit"></i>Прибыль</dt><dd>${drill('profit', t.profit)}</dd></div>
      </dl>
      ${drawable && html`<div class="split" role="img" aria-label="${parts.map(([m, v]) => `${METRICS[m]} ${pct(share(v, t.revenue))}`).join(', ')}">
        ${parts.filter(([, v]) => v > 0).map(([metric, value]) => html`<span class="${metric}" style="flex-grow:${value}"
          data-tip="${METRICS[metric]}: ${rub(value)}, ${pct(share(value, t.revenue))} выручки">${share(value, t.revenue) >= 9 && pct(share(value, t.revenue))}</span>`)}
      </div><p class="note">Куда ушла выручка. Нажмите на любую сумму, чтобы увидеть её операции.</p>`}
    </div>
  </section>`;
}

function products(d) {
  const max = Math.max(...d.by_product.map((p) => Math.abs(p.profit)), 1);
  return html`<section class="panel wide">
    <h2>Какие товары приносят прибыль</h2>
    <div class="scroll"><table>
      <thead><tr><th>Товар</th><th class="r optional">Продано</th><th class="r optional">Выручка</th><th class="r optional">Себестоимость</th>
        <th class="r optional">Расходы</th><th class="r">Прибыль</th><th class="barcol optional"><span class="sr">Сравнение прибыли</span></th><th class="r">Маржинальность</th></tr></thead>
      <tbody>${d.by_product.map((p) => {
        const scope = p.key === null ? { unlinked: true } : { product_id: p.key, name: p.name };
        return html`<tr><th scope="row">${p.name}</th><td class="r optional">${pcs(p.units)}</td>
          ${['revenue', 'cogs', 'expenses', 'profit'].map((m) => html`<td class="r ${m === 'profit' ? 'strong' : 'optional'}">${drill(m, p[m], scope)}</td>`)}
          <td class="barcol optional"><span class="bar ${p.profit < 0 ? 'loss' : ''}" style="width:${(100 * Math.abs(p.profit)) / max}%"
            data-tip="${p.name}: прибыль ${rub(p.profit)}"></span></td>
          <td class="r">${pct(p.margin_pct)}</td></tr>`;
      })}</tbody></table></div>
  </section>`;
}

function expenses(d) {
  const places = d.by_marketplace.filter((m) => m.expenses !== 0);
  if (!places.length) return html`<section class="panel wide"><h2>Где самые высокие расходы</h2><p class="empty">За период расходов нет.</p></section>`;
  const types = TYPE_ORDER.filter((code) => d.expenses.some((e) => e.expense_type === code))
    .map((code) => ({ code, name: d.expenses.find((e) => e.expense_type === code).expense_name }));
  const amount = (place, code) => d.expenses.find((e) => e.marketplace_id === place.key && e.expense_type === code)?.amount ?? 0;
  const max = Math.max(...places.map((m) => sum(types, (t) => Math.max(amount(m, t.code), 0))), 1);
  return html`<section class="panel wide">
    <h2>Где самые высокие расходы</h2>
    <div class="scroll"><table>
      <thead><tr><th>Площадка</th><th class="r">Всего</th><th class="r">Доля в выручке</th>${types.map((t) => html`<th class="r"><i class="key ${t.code}"></i>${t.name}</th>`)}
        <th class="barcol"><span class="sr">Структура расходов</span></th></tr></thead>
      <tbody>${places.map((m) => html`<tr><th scope="row">${m.name}</th>
          <td class="r strong">${drill('expenses', m.expenses, m.key === null ? { unlinked: true } : { marketplace_id: m.key, name: m.name })}</td>
          <td class="r">${pct(share(m.expenses, m.revenue))}</td>
          ${types.map((t) => html`<td class="r">${rub(amount(m, t.code))}</td>`)}
          <td class="barcol"><span class="stack" style="width:${(100 * sum(types, (t) => Math.max(amount(m, t.code), 0))) / max}%">
            ${types.filter((t) => amount(m, t.code) > 0).map((t) => html`<span class="${t.code}" style="flex-grow:${amount(m, t.code)}"
              data-tip="${m.name}, ${t.name.toLowerCase()}: ${rub(amount(m, t.code))}, ${pct(share(amount(m, t.code), m.expenses))} расходов"></span>`)}</span></td></tr>`)}</tbody>
      <tfoot><tr><th scope="row">Итого</th><td class="r strong">${drill('expenses', d.total.expenses)}</td>
        <td class="r">${pct(share(d.total.expenses, d.total.revenue))}</td>${types.map((t) => html`<td class="r">${rub(sum(places, (m) => amount(m, t.code)))}</td>`)}<td class="barcol"></td></tr></tfoot>
    </table></div>
  </section>`;
}

function marketplaces(d) {
  return html`<section class="panel">
    <h2>Площадки</h2>
    <div class="scroll"><table>
      <thead><tr><th>Площадка</th><th class="r">Выручка</th><th class="r">Прибыль</th><th class="r">Маржинальность</th></tr></thead>
      <tbody>${d.by_marketplace.map((m) => {
        const scope = m.key === null ? { unlinked: true } : { marketplace_id: m.key, name: m.name };
        return html`<tr><th scope="row">${m.name}</th><td class="r">${drill('revenue', m.revenue, scope)}</td>
          <td class="r strong">${drill('profit', m.profit, scope)}</td><td class="r">${pct(m.margin_pct)}</td></tr>`;
      })}</tbody></table></div>
  </section>`;
}

function timeline(d) {
  const max = Math.max(...d.timeline.map((p) => p.profit), 0);
  const min = Math.min(...d.timeline.map((p) => p.profit), 0);
  const range = max - min || 1;
  const label = (key) => (d.timeline_step === 'day' ? shortDate(key) : `${key.slice(5)}.${key.slice(0, 4)}`);
  const few = d.timeline.length <= 7;
  const every = Math.ceil(d.timeline.length / 8);
  return html`<section class="panel">
    <h2>Прибыль ${d.timeline_step === 'day' ? 'по дням' : 'по месяцам'}</h2>
    <div class="columns">${d.timeline.map((p, i) => html`<div class="column"
        data-tip="${label(p.key)}: прибыль ${rub(p.profit)}, выручка ${rub(p.revenue)}">
      <div class="plot">
        <span class="${p.profit < 0 ? 'loss' : ''}" style="height:${(100 * Math.abs(p.profit)) / range}%;bottom:${(100 * (Math.min(p.profit, 0) - min)) / range}%"></span>
        ${few && html`<em style="bottom:calc(${(100 * (Math.max(p.profit, 0) - min)) / range}% + 4px)">${rub(p.profit)}</em>`}
        <i style="bottom:${(100 * -min) / range}%"></i>
      </div><small>${i % every === 0 && label(p.key)}</small></div>`)}</div>
    <p class="note">Дни без операций не показаны.</p>
  </section>`;
}

function stock(d, filters) {
  return html`<section class="panel">
    <h2>Деньги в товарных остатках</h2>
    <p class="figure"><button type="button" class="num" data-action="lots" title="Показать партии">${rub(d.stock.value)}</button> <span>${pcs(d.stock.quantity)}${
      filters.date_to ? ` на ${shortDate(filters.date_to)}` : ''}</span></p>
    <table><tbody>${d.stock.products.map((p) => html`<tr><th scope="row">${p.product}</th><td class="r">${pcs(p.quantity)}</td>
      <td class="r strong"><button type="button" class="num" data-action="lots" data-product="${p.product_id}">${rub(p.value)}</button></td></tr>`)}</tbody></table>
    ${filters.marketplace_id && html`<p class="note">Склад общий: фильтр по площадке на остатки не влияет.</p>`}
  </section>`;
}

export function summaryView(d, filters) {
  const warning = d.uncovered_operations > 0 && html`<p class="alert" role="alert"><b>Себестоимость посчитана не полностью.</b>
    ${d.uncovered_operations} опер. не хватает партий закупки, поэтому прибыль завышена. <a href="#sales">Найти в продажах</a> и внести недостающее поступление.</p>`;
  if (!d.by_product.length) {
    return html`${warning}<section class="panel"><h1>За выбранный период продаж нет</h1>
      <p class="empty">Измените период или сбросьте фильтры.</p></section><div class="grid">${stock(d, filters)}</div>`;
  }
  const notes = insights(d);
  return html`${warning}${result(d.total)}
    ${notes.length > 0 && html`<section class="insights"><h2>Главное</h2><ul>${notes.map((n) => html`<li>${n}</li>`)}</ul></section>`}
    <div class="grid">${products(d)}${expenses(d)}${marketplaces(d)}${timeline(d)}${stock(d, filters)}</div>`;
}
