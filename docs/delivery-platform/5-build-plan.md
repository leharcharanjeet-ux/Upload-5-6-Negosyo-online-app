# 5. Flows, database, budget and phases

## User flows

**Customer or restaurant books**
1. Enter pickup, drop-off, item type and value.
2. See Direct and Pooled side by side: price, latest arrival, maximum stops, maximum detour, and any surge with its reason.
3. Choose. The price locks. Pay by GCash, Maya, QR Ph or cash.
4. Receive a tracking link and a delivery code.
5. After pickup, see the rider's name, photo, plate and live route.
6. If a promise is broken, a credit appears without asking.

Changing the address cancels the old quote and shows a new price to accept first.

**Rider**
1. Start a shift with a selfie. If it fails, a person reviews it. The rider is not locked out automatically.
2. See an offer: pay after commission, commission, distance, stops, area. Declining has no penalty.
3. Arrive, and the waiting clock starts. Scan the pickup QR, confirm the plate, photograph the sealed package.
4. Deliver. Enter the customer's code and take the drop-off photo.
5. See earnings at once, with the calculation. Appeal any penalty, and a named person replies.

**Restaurant:** Book, tap "Food ready", show the QR code, track, see the month's fees, file a claim.

**Claim**
1. Choose the order and the problem. Order details fill in automatically.
2. Add photos and an amount.
3. Check and submit. The reply date shows immediately.

₱500 or less with complete checks gets a target decision within 24 hours. Unclear cases go to a person. Larger ones go to the insurer, and each status is visible.

**Admin:** Approve riders and restaurants, watch live trips, edit rules, decide claims and appeals, reconcile cash, view pilot results.

**When things go wrong**

| Problem | What happens |
|---|---|
| No rider accepts | At the time shown, the customer may wait or cancel free |
| Customer has no code | Support verifies them by phone and records an override |
| Five wrong codes | The code locks and support steps in |
| Customer is absent | Rider waits 10 minutes, then returns the order. The return is paid |
| No signal | The app saves photos and scans, then sends them later |
| Pooled partner is late | The second order is released so the first keeps its promise |
| Payment provider is down | Offer cash. Never charge twice |

## Proposed rules (all editable)

- **Credits:** up to 10 minutes late, ₱15. Later than that, half the delivery fee. Over 30 minutes, all of it. An extra stop or detour, ₱15. The largest one applies. Riders never pay for credits.
- **Surge:** 1.0x to 1.3x, for heavy rain, few riders or a holiday. Businesses on fixed zone rates pay no surge.

## Database

[schema.sql](schema.sql) has 29 tables: people, prices, orders, trips, checks, money, claims, penalties and logs. I loaded it into PostgreSQL 16. The database itself refused a 1.4x surge, a surge with no reason, a third stop for hot food, and edits to a locked price or past rules.

Some rules still need app code and tests: the 15-minute detour, balanced ledger entries, and automatic deletion.

## Technology

| Part | Choice | Why |
|---|---|---|
| Server | Python, FastAPI | Readable, and quick to test |
| Database | PostgreSQL | Safe for money |
| Web pages | One React app for customer, restaurant and admin | One thing to maintain |
| Rider app | Kotlin, Android 8 and up | Camera and location work reliably on low-cost phones |
| Payments | One licensed gateway, sandbox first | We never store wallet details |
| Maps | One provider behind our own interface | Can be replaced if costs rise |

## Pilot budget

| Item | Pesos |
|---|---|
| Operations lead, 3 months | 135,000 |
| Two support and dispatch staff, 3 months | 150,000 |
| Engineer to review my code and be on call, part-time, 3 months | 120,000 |
| Lawyer, permits, company and tax set-up | 150,000 |
| Independent security test | 80,000 |
| Onboarding, training, printing, test phones | 60,000 |
| Rider hourly guarantee, 60 days | 53,455 |
| Insurance minimum premium | 50,000 |
| Loaned insulated bags and kits | 30,000 |
| Hosting, SMS, maps, app store, 3 months | 30,000 |
| Contingency, 15% | 128,768 |
| **Total** | **987,223** |

Say **₱1 million**, plus any paid-up capital the courier authority requires (possibly ₱300,000, held rather than spent). These are estimates, not quotes. Over 4,800 orders, the order result adds about ₱39,000 with the ₱15 fee, or loses about ₱39,000 without it. If riders must be employees, the budget rises.

## Build phases

I stop after each phase, show it working, explain it simply and wait for approval. My part of each phase should take under an hour. Your testing and the outside approvals will set the calendar.

| Phase | You get | Done when | Waits on |
|---|---|---|---|
| 1. Price and booking | Accounts, zones, Direct and Pooled quotes, locked price, booking page in both languages | Tests prove the price cannot change and surge cannot pass 1.3x | Your approval |
| 2. Dispatch and rider app | Offers with full pay, waiting time, minimum pay, tracking | A full order runs on a real Android phone, including with no signal | A test phone |
| 3. Handover and payments | Selfie, plate, QR, code, photos, sandbox payments, cash, ledger | Duplicate payment messages charge once and the ledger balances | Gateway sandbox account |
| 4. Pooling and restaurant dashboard | Matching, promise tracking, automatic credits, "Food ready" | Simulated days show no broken limit without a credit | Interview results |
| 5. Claims, appeals and admin | 3-step claims, insurer status, appeals, pilot measures | Every claim and appeal has an owner and a deadline | Claim limits from insurer and lawyer |
| 6. Pilot readiness | Security test fixes, backups, privacy tools, staff guide | 50 supervised test deliveries, and no open serious issue | Permits, insurance, live payments, Play Store |
| 7. 60-day pilot | Weekly results and fixes | Decision below | Everything above |

Face matching starts as a human check. Automatic matching comes later, only if privacy advice allows it.

## Pilot measures

| Measure | Definition | Target | Stop and fix if |
|---|---|---|---|
| On time | Delivered by the promised latest arrival | 90% | Under 80% for a week |
| Rider income per hour | (Pay - fuel) / hours online, waiting included | ₱94 or more | Under ₱75 for a week |
| Cancellations | Cancelled after booking, by cause | Under 7% | Over 12% |
| Claim time | Submission to decision, small claims | 90% within 24 hours | Any over 72 hours |
| Repeat bookings | Restaurants booking again within 7 days | 7 of 10 | Under 5 of 10 |
| Profit per order | Before fixed costs, from the ledger | ₱5 or more | Below zero after day 30 |

**Expand** only if on-time rate, rider income and profit all meet target in the last 30 days. **Close** if restaurants will not pay the fee. Targets are proposals until the interviews are done.
