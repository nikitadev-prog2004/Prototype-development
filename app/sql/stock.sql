-- Остатки по партиям на конец дня :date_to (NULL = на текущий момент).
-- Остаток партии = приход - списания FIFO + возвраты (строки с минусом).
WITH used AS (
    SELECT a.receipt_id, SUM(a.quantity) AS quantity
      FROM fifo_allocations a
      JOIN sales_operations o ON o.id = a.operation_id
     WHERE :date_to IS NULL OR o.op_date <= :date_to
     GROUP BY a.receipt_id
)
SELECT r.id AS receipt_id, r.product_id, p.name AS product, r.receipt_date,
       r.quantity AS received, r.unit_cost_kop AS unit_cost,
       r.quantity - COALESCE(u.quantity, 0)                       AS remaining,
       (r.quantity - COALESCE(u.quantity, 0)) * r.unit_cost_kop   AS value
  FROM receipts r
  JOIN products p  ON p.id = r.product_id
  LEFT JOIN used u ON u.receipt_id = r.id
 WHERE (:date_to    IS NULL OR r.receipt_date <= :date_to)
   AND (:product_id IS NULL OR r.product_id    = :product_id)
 ORDER BY p.name, r.receipt_date, r.id;
