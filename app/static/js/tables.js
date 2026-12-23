// Разделы с таблицами: продажи, поступления, остатки, загрузка данных.
import { date, html, pcs, pct, rub, share } from './lib.js';
import { opName } from './details.js';

const total = (rows, key) => rows.reduce((sum, row) => sum + row[key], 0);

export function salesView({ operations }) {
  if (!operations.length) return html`<section class="panel"><h1>Продажи</h1><p class="empty">За период продаж нет. Измените фильтры или добавьте продажу.</p></section>`;
  const revenue = total(operations, 'revenue');
  const profit = total(operations, 'profit');
  return html`<section class="panel"><h1>Продажи</h1><p class="note">Нажмите на дату, чтобы увидеть расчёт операции.</p>
    <div class="scroll"><table><thead><tr><th>Дата</th><th>Операция</th><th>Площадка</th><th>Товар</th><th class="r">Кол-во</th><th class="r">Цена</th>
      <th class="r">Выручка</th><th class="r">Себестоимость</th><th class="r">Расходы</th><th class="r">Прибыль</th><th class="r">Маржинальность</th></tr></thead>
    <tbody>${operations.map((op) => html`<tr>
      <td><button type="button" class="num" data-action="operation" data-id="${op.id}">${date(op.op_date)}</button></td>
      <td>${opName(op)}${op.uncovered_qty > 0 && html` <span class="tag warn">нет партии: ${pcs(op.uncovered_qty)}</span>`}</td>
      <td>${op.marketplace}</td><td>${op.product}</td><td class="r">${op.quantity}</td><td class="r">${rub(op.unit_price)}</td>
      <td class="r">${rub(op.revenue)}</td><td class="r">${rub(op.cogs)}</td><td class="r">${rub(op.expenses)}</td>
      <td class="r strong">${rub(op.profit)}</td><td class="r">${pct(share(op.profit, op.revenue))}</td></tr>`)}</tbody>
    <tfoot><tr><th scope="row" colspan="6">Итого</th><td class="r">${rub(revenue)}</td><td class="r">${rub(total(operations, 'cogs'))}</td>
      <td class="r">${rub(total(operations, 'expenses'))}</td><td class="r strong">${rub(profit)}</td><td class="r">${pct(share(profit, revenue))}</td></tr></tfoot>
    </table></div></section>`;
}

export function receiptsView(rows, filters) {
  if (!rows.length) return html`<section class="panel"><h1>Поступления</h1><p class="empty">За период поступлений нет. Измените фильтры или добавьте поступление.</p></section>`;
  const cost = rows.reduce((sum, r) => sum + r.received * r.unit_cost, 0);
  return html`<section class="panel"><h1>Поступления</h1>
    ${filters.marketplace_id && html`<p class="note">Закупки общие для всех площадок: фильтр по площадке здесь не действует.</p>`}
    <div class="scroll"><table><thead><tr><th>Дата</th><th>Товар</th><th class="r">Кол-во</th><th class="r">Цена закупки</th><th class="r">Сумма</th>
      <th class="r">Списано</th><th class="r">Остаток</th><th class="r"><span class="sr">Действия</span></th></tr></thead>
    <tbody>${rows.map((r) => html`<tr><td>${date(r.receipt_date)}</td><td>${r.product}</td><td class="r">${r.received}</td><td class="r">${rub(r.unit_cost)}</td>
      <td class="r strong">${rub(r.received * r.unit_cost)}</td><td class="r">${r.received - r.remaining}</td><td class="r">${r.remaining}</td>
      <td class="r"><button type="button" class="link" data-action="delete-receipt" data-id="${r.receipt_id}"
        aria-label="Удалить поступление ${r.product} от ${date(r.receipt_date)}">Удалить</button></td></tr>`)}</tbody>
    <tfoot><tr><th scope="row" colspan="2">Итого</th><td class="r">${total(rows, 'received')}</td><td></td><td class="r strong">${rub(cost)}</td>
      <td class="r">${total(rows, 'received') - total(rows, 'remaining')}</td><td class="r">${total(rows, 'remaining')}</td><td></td></tr></tfoot>
    </table></div></section>`;
}

export function stockView(stock, filters) {
  return html`<section class="panel"><h1>Остатки ${filters.date_to ? `на конец ${date(filters.date_to)}` : 'на текущий момент'}</h1>
    <p class="figure">${rub(stock.value)} <span>${pcs(stock.quantity)}</span></p>
    <p class="note">Склад общий для всех площадок. Начало периода и площадка на остатки не влияют.</p>
    <div class="scroll"><table><thead><tr><th>Товар и партия</th><th class="r">Поступило</th><th class="r">Остаток</th><th class="r">Цена закупки</th><th class="r">Стоимость остатка</th></tr></thead>
    <tbody>${stock.products.map((p) => html`<tr class="group"><th scope="row">${p.product}</th><td class="r">${p.lots.reduce((s, l) => s + l.received, 0)}</td>
        <td class="r">${p.quantity}</td><td class="r"></td><td class="r strong">${rub(p.value)}</td></tr>
      ${p.lots.map((l) => html`<tr class="${l.remaining === 0 && 'spent'}"><td class="indent">Партия от ${date(l.receipt_date)}${l.remaining === 0 && ', израсходована'}</td>
        <td class="r">${l.received}</td><td class="r">${l.remaining}</td><td class="r">${rub(l.unit_cost)}</td><td class="r">${rub(l.value)}</td></tr>`)}`)}</tbody>
    </table></div></section>`;
}

export function syncView({ batch, last_batch: last, runs }) {
  return html`<section class="panel"><h1>Загрузка данных</h1>
    <p class="lead">Продажи задания приходят из имитации API Ozon и Wildberries. Здесь можно проверить, что повторная загрузка не создаёт дублей,
      а изменения задним числом пересчитывают прибыль.</p>
    <div class="actions">
      <button type="button" class="btn" data-action="sync" data-mode="repeat">Повторить загрузку</button>
      <button type="button" class="btn primary" data-action="sync" data-mode="corrections" ${batch >= last && html`disabled`}>Загрузить корректировки задним числом</button>
      <button type="button" class="btn danger" data-action="reset">Вернуть исходные данные</button>
    </div>
    <p class="note">${batch >= last ? 'Корректировки уже загружены. Чтобы повторить сценарий, верните исходные данные.'
      : 'В корректировках: опоздавшая продажа 04.12, новая комиссия Ozon за 05.12 и возврат Wildberries 08.12.'}</p>
  </section>
  <section class="panel"><h2>Журнал загрузок</h2>
    <ol class="runs">${runs.map((r) => html`<li>
      <div class="run-head"><b>${r.marketplace}</b> <span>${new Date(`${r.started_at.replace(' ', 'T')}Z`).toLocaleString('ru-RU')}</span>
        <span class="tag ${r.complete ? 'ok' : 'warn'}">${r.complete ? '✓ сверка сошлась' : '! есть расхождение'}</span></div>
      <p>Новых ${r.created}, обновлено ${r.updated}, без изменений ${r.unchanged}, с ошибкой ${r.failed}.
        Операций ${r.actual_ops} из ${r.expected_ops}, выручка ${rub(r.actual_revenue_kop)} из ${rub(r.expected_revenue_kop)}.</p>
      ${r.profit_before_kop !== r.profit_after_kop && html`<p>Прибыль за всё время: ${rub(r.profit_before_kop)} → <b>${rub(r.profit_after_kop)}</b></p>`}
      ${(r.changes.length + r.errors.length) > 0 && html`<ul>${r.changes.map((c) => html`<li>${c}</li>`)}${r.errors.map((e) => html`<li class="warn">${e}</li>`)}</ul>`}
    </li>`)}</ol></section>`;
}
