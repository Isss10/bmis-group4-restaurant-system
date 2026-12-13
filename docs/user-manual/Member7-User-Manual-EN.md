# Restaurant Reservation & Ordering System

**Illustrated five-module user manual — English review draft**

JC2001 BMIS Group 4 | Member 7 | 9 December 2026

> Actual browser screenshots from baseline `45786b7`, cropped from the original evidence. Some membership screens retain Chinese interface labels. API-only checks and unverified functionality are explicitly identified. This draft is not a final release acceptance statement.

## 01 · About this manual

*Introduction — Illustrated five-module user manual | Review draft*

**Audience:** Customers, waiters, managers and administrators. Prepared for JC2001 BMIS Group 4.

**Version:** 9 December 2026. The screenshots are from Member 7's actual browser acceptance checks against baseline 45786b7, using synthetic test data rather than production records. Member 4's 9 December regression handover supplements the documented capabilities and limitations.

**How to use this guide:** Identify your role and sign-in entry point first, then follow the reservation, ordering, membership, review and management dashboard workflows. Staff and managers must use appropriately authorized accounts.

**Reading the screenshots:** The original screenshots are retained as evidence. Some membership screens use Chinese interface labels; English descriptions and captions explain their purpose. Screenshots do not represent a newly translated interface.

**Draft limitations:** API checks are distinguished from browser operations. Unimplemented or unverified interfaces are not illustrated with invented screenshots. Reviews, points, coupons and recommendations require further verification against the integrated release.

### Contents

- 02 — Sign-in, roles and access
- 03 — Create a table reservation
- 04 — Confirm and track reservations
- 05 — Browse the menu and submit an order
- 06 — Staff Desk: reservations and orders
- 07 — Membership and account management
- 08 — Points, tiers and coupons
- 09 — Ratings and reviews
- 10 — Management dashboard and recommendations

## 02 · Sign-in, roles and access

*Getting started — Obtain the system address and appropriate access rights from the deployment administrator.*

**Customers:** The separate membership frontend provides registration, sign-in and a personal profile. Sign in with your own account. In this acceptance run, customer sessions in the main system were established through the actual login API; automatic session sharing between the two frontends has not been verified.

**Staff and managers:** Select Staff Desk or Manager Dashboard in the main system. Use an authorized waiter, manager or administrator account for staff operations. Only managers and administrators may read management statistics.

**Deployment:** The project uses Python 3.11, MySQL 8 and Vue 3. Follow MEMBERSHIP_AUTH.md for membership setup (Node.js 22, pnpm 11; development frontend localhost:5173, backend 127.0.0.1:8000). Administrators are responsible for initial setup and database migrations. Do not reinitialize an existing business database.

**Security:** There is no default password. Sign in again if your session expires or you receive HTTP 401. HTTP 403 indicates insufficient permissions. Use separate browser sessions for different roles.

**Membership sign-in screen:** Enter your email and password and select the sign-in button. The original screen uses Chinese interface text.

![Figure 1. Separate membership sign-in screen (cropped original).](images/member7-en/01_membership_login.png)

*Figure 1. Separate membership sign-in screen (cropped original).*

## 03 · Create a table reservation

*Module 1 | Reservations — Customer workflow: select a date, time, table and party size.*

**Step 1:** Open the main system and select Book a Table. Check Date, Time, Table ID and Guests.

**Step 2:** Select Book Now to submit. Avoid repeated clicks. Check the record and its current status under My Reservations.

**Step 3:** The initial reservation in the acceptance check entered HELD. If the table and time conflict, choose another table or time slot. The test observed HTTP 409 / code 20001.

**Expected result:** A matching record marked HELD in My Reservations means the table is temporarily held, not finally confirmed.

![Figure 2. Reservation form (cropped original).](images/member7-en/02_booking_form.png)

*Figure 2. Reservation form (cropped original).*

![Figure 3. Reservation displayed in HELD status.](images/member7-en/03_booking_held.png)

*Figure 3. Reservation displayed in HELD status.*

## 04 · Confirm and track reservations

*Module 1 | Reservations — Distinguish a temporary hold, confirmation and staff actions after arrival.*

**Customers:** Return to Book a Table and check the time, party size and status in My Reservations. To cancel, use the available Cancel action and check the resulting status after confirmation.

**Confirmation:** In this acceptance run, the actual API changed HELD to CONFIRMED, and the browser displayed the result. Direct customer confirmation through this screen has not been verified; use the confirmation entry point provided by the deployed version.

**Staff:** After confirmation, use Staff Desk to select an allowed target status. Select SEATED when the party arrives and COMPLETED when service is finished, as appropriate.

**Seven reservation states:** HELD: temporarily held; CONFIRMED: confirmed; SEATED: seated; COMPLETED: finished; CANCELLED: cancelled; EXPIRED: hold expired; NO_SHOW: party did not arrive. Browser actions have not been verified for every state.

**Conflict handling:** If a reservation conflicts with another booking or a stale version, refresh the list and check the latest state before retrying. Do not repeatedly submit an outdated action.

![Figure 4. CONFIRMED displayed after API confirmation; this is not a browser confirmation action.](images/member7-en/05_booking_confirmed_via_api.png)

*Figure 4. CONFIRMED displayed after API confirmation; this is not a browser confirmation action.*

## 05 · Browse the menu and submit an order

*Module 2 | Ordering — Confirm the reservation before submitting the shopping cart.*

**Step 1:** Select Menu, browse the categories and dishes, then select Add to Cart.

**Step 2:** In Shopping Cart, check item quantities and Total. Complete Name on order and Reservation ID (Required).

**Step 3:** Select Submit Order and look for the success notification. If submission fails, check the reservation status and whether an order has already been created before retrying.

**Example:** The acceptance check used one Demo Roast Chicken at $25. The cart total was $25, and the order was linked to the reservation and persisted. This demonstrates order submission, not actual payment.

![Figure 5. Cart and reservation ID; original test notifications are retained.](images/member7-en/06_checkout.png)

*Figure 5. Cart and reservation ID; original test notifications are retained.*

![Figure 6. Cart after successful order submission.](images/member7-en/07_order_submitted.png)

*Figure 6. Cart after successful order submission.*

## 06 · Staff Desk: reservations and orders

*Module 2 | Ordering — Use an authorized staff account.*

**Step 1:** Open Staff Desk and sign in. Check the Signed in as role, then select Refresh to retrieve the latest Reservations and Orders.

**Step 2:** Select SEATED for an arriving party. Advance reservations only through transitions allowed by the interface.

**Step 3:** For pending orders, advance through ACCEPTED, PREPARING, SERVED and COMPLETED. Check the order ID and status at every step.

**Step 4:** When service is finished, verify the final reservation and order states. Select Sign out when leaving the desk. Cancellation and other changes must follow the currently allowed transitions.

![Figure 7. Staff lists and available status transitions.](images/member7-en/09_staff_live_lists.png)

*Figure 7. Staff lists and available status transitions.*

![Figure 8. Completed reservation and order.](images/member7-en/12_reservation_completed.png)

*Figure 8. Completed reservation and order.*

## 07 · Registration, sign-in and account management

*Module 3 | Membership — Separate membership frontend: customers and administrators use different accounts.*

**Customer registration:** Open registration, enter your email, display name and password, and submit. After registration, sign in to view your profile and role. Refresh to check session recovery. Sign in again after signing out.

**Administrators:** Sign in and open account management. Review the list and create staff accounts when required. This run verified waiter account creation and list display; role changes and account activation or deactivation were not exercised.

**Access and security:** Customers cannot assign themselves a staff role. Administrators must verify the target account before making changes. If code 20004 appears, refresh the list and check the updated record before retrying. Do not share real credentials.

**Interface note:** The registration and account management screenshots retain the original Chinese interface. The registration fields correspond to email, display name and password.

![Figure 9. Customer registration form.](images/member7-en/02_customer_registration.png)

*Figure 9. Customer registration form.*

![Figure 10. Administrator account list, using synthetic accounts.](images/member7-en/07_admin_waiter_created.png)

*Figure 10. Administrator account list, using synthetic accounts.*

## 08 · Points, tiers and coupons

*Module 3 | Membership — Verified server-side behavior, not an end-to-end browser payment workflow.*

**Order points:** Eligible completed member orders earn points according to system rules. In Member 7's $25 example, the order earned 2 points, and replaying the completion event left the balance unchanged at 2. Member 4's separate 50-unit order earned 5 points. These are separate tests.

**Balance and redemption:** Use authorized interfaces to query points. Member 4's handover reports that redeeming 3 points from a balance of 10 left 7; a retry did not deduct points twice. Actual balances and redemption rules depend on the server response.

**Coupons:** Member 4's handover verified a 10% discount quotation from 25.00 to 22.50. A quotation is not a charged amount and does not establish browser coupon selection or payment.

**Current limitation:** On baseline 45786b7, the separate membership frontend was verified for authentication and account management only. Points, tier and coupon screens were not verified. Do not look for unverified controls on the sign-in page.

**Authorized integration testing:** GET /api/v1/membership/me; GET /api/v1/membership/points; POST /api/v1/membership/points/redeem; POST /api/v1/membership/coupons/quote. Check the current OpenAPI contract for request fields and authorized roles.

**Final revision:** If the integrated version includes points, tiers and coupons in the frontend, add actual screenshots and verify that coupon selection, checkout, points and reported revenue refer to the same transaction.

![Figure 11. Verified profile screen; this is not a points or coupon screen.](images/member7-en/03_customer_profile.png)

*Figure 11. Verified profile screen; this is not a points or coupon screen.*

## 09 · Ratings and reviews

*Module 4 | Reviews — Partially verified module. Known defects must not be treated as normal functionality.*

**Expected customer workflow:** After completing your own order, review only dishes you actually purchased. Submit a rating and comment. Only approved reviews should affect public statistics and rankings. A formal browser entry point has not been confirmed, so no review form is depicted.

**Verified capability:** Member 7 submitted a review through the actual API (HTTP 201 / code 0) and retrieved the ranking (HTTP 200).

**Known limitation 1 | REV-01:** Member 4's latest recheck still accepted a review of an unpurchased dish (HTTP 201 / code 0), contrary to FR-REV-01.

**Known limitation 2 | REV-02:** A pending five-star review appeared in public rankings before approval. Its appearance does not establish that moderation has been completed.

**Known limitation 3 | REV-03:** The ranking response lacks a valid timestamp. The review and API owners must recheck this field.

**Available endpoint:** GET /api/v1/reviews/dishes/ranking was exercised. Confirm the current API contract for submission, moderation lists and moderation updates. This guide does not invent unverified browser controls.

**Final revision:** After Member 9's fixes, verify rejection of unpurchased-dish reviews, statistics for pending, approved and rejected reviews, and the response timestamp. Add screenshots only after the actual browser interface has been verified.

## 10 · Management dashboard and recommendations

*Module 5 | Analytics and recommendations — Manager Dashboard requires manager or administrator access.*

**Step 1:** Open Manager Dashboard with an authorized account and select Reporting period. The default is the last 30 days.

**Step 2:** Review Total Revenue, Completed Orders, Total Reservations, the revenue trend and demand heatmap. Member 7's example displayed $25.00 and one completed order.

**Step 3:** A dash (--) for table turnover or no-show rate must not be read as zero. Missing or unavailable metrics require sufficient data before interpretation.

**Recommendations:** The historical recommendation endpoint has a contract discrepancy. The recommendation UI has not been verified. Add instructions after checking the current contract and interface.

**Reporting a problem:** Record the time, role, action, error message and request_id. Do not include passwords, cookies, tokens or database connection credentials.

![Figure 12. Actual management dashboard (cropped original).](images/member7-en/13_manager_dashboard.png)

*Figure 12. Actual management dashboard (cropped original).*

## Evidence and version references

- Member 7 acceptance materials: PR #69, commit 4832b85 (https://github.com/Isss10/bmis-group4-restaurant-system/pull/69). Original screenshot evidence: docs/testing/member7/evidence/screenshots/ in that PR.
- Member 4's 9 December regression handover: main 656fa6c, PR #69 4832b85, PR #70 67a4ea2. Combined post-merge regression remains pending; the handover's latest raw artifacts have not been independently rechecked by Member 7.
- Authentication setup: MEMBERSHIP_AUTH.md in docs/user-manual/. Refer to the corresponding PR if evidence has not yet been merged into main.
