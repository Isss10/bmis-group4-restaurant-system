# Recording the manager dashboard

Use a dedicated **non-production MySQL 8 demo database**. Check that the API
and these commands use the same `APP_DB_*` settings. Run them in the project
root with the project's Python environment active.

## Prepare the recording database

1. Run `python -m alembic upgrade head`.
2. For an empty user table, run
   `python scripts/bootstrap_admin.py --email admin@example.com` and choose a
   private password of at least 12 characters (maximum 72 UTF-8 bytes).
   Skip this step if the demo database already has an active administrator.
   Bootstrap must precede registration and seeding.
3. Run `python scripts/seed.py --apply`. Omitting `--apply` exercises the
   inserts and rolls them back. MySQL may still advance auto-increment IDs.
4. Run the same command again to verify that it reports `Already seeded`.
   The batch and its audit marker commit together. A repeat leaves both
   the records and their original dates intact. Name conflicts abort the
   batch. Choose a separate demo database if the names are already in use.

The batch adds 20 operational tables (19 available and 1 occupied), 50 dishes,
100 disabled synthetic customer accounts, 500 reservations, 500 completed orders
with item prices, and 200 approved reviews of purchased dishes. The 480 completed
visits include 20 parties that placed a second order. The other visits comprise
19 no-shows and one seated party. Existing rows count towards dashboard totals.
This is synthetic history. It does not replay loyalty awards, create staff
credentials or import any personal records.

## Show the charts

Follow the [application startup guide](MEMBERSHIP_AUTH.md) to start the API
and both web apps. With the default development ports, use one browser origin
throughout the recording.

1. Open [Sign in](http://127.0.0.1:5173/membership/) through the restaurant
   frontend. Use an existing **manager** or **admin** email and password.
   An administrator can create a manager from Account management.
2. Select **Browse restaurant**, wait for **My Account**, then select
   **Manager Dashboard**. The separate Staff Desk login does not establish
   the membership session used here.
3. Leave the reporting period blank for the latest 30 days. Look for the
   revenue line, turnover bars and coloured hourly cells. If reusing an older
   demo, select the 30 days ending on the UTC date printed at the first commit.
   The batch spans that date and the preceding 89 days.
4. In Network, confirm HTTP 200 for `summary`, `revenue`, `table-turnover` and
   `demand-heatmap` under `/api/v1/analytics/`. For 401 or 403 check sign-in
   and role first. If requests succeed but charts are empty, check the date
   range and the API database. The smaller five-table catalogue fixture alone
   does not supply revenue or booking history.
