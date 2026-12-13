# Dining table API (M8)

Both endpoints require a valid bearer access token (customer, waiter, manager or
admin). They use the shared response envelope and the versioned API prefix.

| Method and path | `data` | Meaning |
| --- | --- | --- |
| `GET /api/v1/dining-tables/available` | Array of table objects | Catalogue rows whose status is exactly `available`, ordered by ID |
| `GET /api/v1/dining-tables/available-count` | `{"available_count": 3}` | SQL count of the same rows; zero for an empty catalogue |

Table objects contain `id` (integer), `table_no` (string), `zone` (string or null),
`seats` (positive integer) and `status` (`available`, `occupied`, `inactive`).

Example count response:

```json
{
  "code": 0,
  "message": "ok",
  "data": {"available_count": 3},
  "request_id": "example-request",
  "timestamp": "2026-12-10T08:00:00Z"
}
```

Missing authentication returns HTTP 401 / code 30001. These read-only endpoints
do not modify catalogue status. They do not answer whether a particular future
reservation slot is free; that remains the reservation module's responsibility.

## M6 integration

The two availability endpoints count only `available`. The merged M6 analytics
reader intentionally counts **available + occupied** as operational tables and
excludes `inactive` when calculating turnover and zone capacity. An occupied table
still contributes to the restaurant's capacity. Do not use `available_count` as
the turnover denominator. This documents the behavior of main at `20c9435`,
including `tests/unit/test_dining_table_analytics.py`; it differs from the older
chat description that excluded occupied tables from turnover.

M6 reads `dining_tables` through its existing SQL reader. Once the migration has
run, no adapter or frontend change is required. The five-row seed gives 3 available
tables, 4 operational tables and 20 operational seats. The inactive private table
is excluded from capacity. See [schema contract](../contracts/schema.md).
