-- Отчёт о прибыли и убытках в разрезе :group_by = total | product | marketplace | day | month.
-- Источник - единая лента v_pnl_lines (выручка + себестоимость FIFO + расходы).
WITH lines AS (
    SELECT *
      FROM v_pnl_lines
     WHERE (:date_from      IS NULL OR entry_date    >= :date_from)
       AND (:date_to        IS NULL OR entry_date    <= :date_to)
       AND (:marketplace_id IS NULL OR marketplace_id = :marketplace_id)
       AND (:product_id     IS NULL OR product_id     = :product_id)
),
grouped AS (
    SELECT CASE :group_by
               WHEN 'product'     THEN product_id
               WHEN 'marketplace' THEN marketplace_id
               WHEN 'day'         THEN entry_date
               WHEN 'month'       THEN substr(entry_date, 1, 7)
           END                                                            AS key,
           SUM(units)                                                     AS units,
           SUM(CASE WHEN metric = 'revenue' THEN amount_kop ELSE 0 END)   AS revenue,
           SUM(CASE WHEN metric = 'cogs'    THEN amount_kop ELSE 0 END)   AS cogs,
           SUM(CASE WHEN metric = 'expense' THEN amount_kop ELSE 0 END)   AS expenses
      FROM lines
     GROUP BY 1
)
SELECT g.key,
       CASE :group_by
           WHEN 'product'     THEN COALESCE(p.name, 'Не распределено')
           WHEN 'marketplace' THEN COALESCE(m.name, 'Не распределено')
           ELSE g.key
       END                                                                AS name,
       g.units, g.revenue, g.cogs, g.expenses,
       g.revenue - g.cogs - g.expenses                                    AS profit,
       CASE WHEN g.revenue > 0
            THEN ROUND(100.0 * (g.revenue - g.cogs - g.expenses) / g.revenue, 2)
       END                                                                AS margin_pct
  FROM grouped g
  LEFT JOIN products     p ON :group_by = 'product'     AND p.id = g.key
  LEFT JOIN marketplaces m ON :group_by = 'marketplace' AND m.id = g.key
 ORDER BY CASE WHEN :group_by IN ('day', 'month') THEN g.key END,
          profit DESC;
