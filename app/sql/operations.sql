-- Продажи и возвраты с финансовым результатом каждой операции.
SELECT o.id, o.op_type, o.op_date, o.quantity, o.unit_price_kop AS unit_price,
       o.source, o.external_id, o.uncovered_qty,
       o.marketplace_id, m.name AS marketplace, o.product_id, p.name AS product,
       orig.op_date AS original_date
  FROM sales_operations o
  JOIN marketplaces m ON m.id = o.marketplace_id
  JOIN products p     ON p.id = o.product_id
  LEFT JOIN sales_operations orig ON orig.id = o.original_operation_id
 WHERE (:date_from      IS NULL OR o.op_date       >= :date_from)
   AND (:date_to        IS NULL OR o.op_date       <= :date_to)
   AND (:marketplace_id IS NULL OR o.marketplace_id = :marketplace_id)
   AND (:product_id     IS NULL OR o.product_id     = :product_id)
 ORDER BY o.op_date DESC, o.id DESC;
