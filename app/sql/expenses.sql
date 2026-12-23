-- Расходы по площадкам и статьям за период.
SELECT f.marketplace_id, COALESCE(m.name, 'Не распределено') AS marketplace,
       f.expense_type, t.name AS expense_name, SUM(f.amount_kop) AS amount
  FROM finance_entries f
  JOIN expense_types t      ON t.code = f.expense_type
  LEFT JOIN marketplaces m  ON m.id = f.marketplace_id
 WHERE (:date_from      IS NULL OR f.entry_date    >= :date_from)
   AND (:date_to        IS NULL OR f.entry_date    <= :date_to)
   AND (:marketplace_id IS NULL OR f.marketplace_id = :marketplace_id)
   AND (:product_id     IS NULL OR f.product_id     = :product_id)
 GROUP BY f.marketplace_id, f.expense_type
 ORDER BY f.marketplace_id, amount DESC;
