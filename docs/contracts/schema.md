# Dining Table Schema Contract

## Table: dining_tables
| Field | Type | Constraint | Description |
| ---- | ---- | ---- | ---- |
| id | int | PK | Primary key |
| table_number | string | Not null, unique | Table identifier |
| zone | string | Not null | Area / section of restaurant |
| seats | int | Not null | Max seating capacity |
| is_active | boolean | Default true | Whether table is available |

Notes:
- This table is for restaurant table management, supporting reservation statistics by zone and seat count.
- Alembic auto migration is currently blocked by other module import issues; formal migration will be added later.
