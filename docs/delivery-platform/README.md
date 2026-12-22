# [APP NAME]: plan for approval

"Know the price, know the route, know who has your order."

Prepared 22 December 2026. No product code has been written.

| Read | What it holds |
|---|---|
| [1-interviews.md](1-interviews.md) | Questions for 10 restaurants and 20 riders |
| [2-competitor-rates.md](2-competitor-rates.md) | Rates, sources, dates and how far to trust each |
| [3-profit-per-order.md](3-profit-per-order.md) | Profit at 8%, 10% and 12%, rider income, proposed changes |
| [4-lawyer-questions.md](4-lawyer-questions.md) | Permits, tax, privacy, insurance, rider status |
| [5-build-plan.md](5-build-plan.md) | User flows, database, budget, phases, pilot measures |
| [schema.sql](schema.sql) | Draft database, loaded and checked on PostgreSQL 16 |
| [model/profit_model.py](model/profit_model.py) | The calculator behind file 3 |

## The answer in short

**As briefed, the business loses about ₱7 to ₱9 on every order, at every commission level.**
On a ₱64 average delivery, 12% earns ₱7.67. Costs are about ₱15. This is before salaries.

**Adding a ₱15 fee per order, paid by the restaurant, turns that into about ₱8 profit at 10%.**
Staff and fixed costs of about ₱145,000 a month would then need roughly 590 orders a day.
The pilot will not break even. Its purpose is to prove people will pay and riders earn enough.

Many cost inputs are my estimates, marked GUESS in the calculator. Interviews and written quotes must replace them.

## Assumptions in the brief that I challenge

1. **"Commission can fund this."** It cannot at these distances. See file 3.
2. **"20 riders for 10 restaurants."** At 80 orders a day, 20 riders each online for 8 hours earn about ₱24 an hour after fuel. The minimum wage works out to about ₱94. Approve 20 riders, but open only about 7 places per meal peak and guarantee an hourly minimum.
3. **"Pooling is an advantage."** Lalamove already sells Pooling. The advantage is the written promise and the automatic credit. With 80 orders a day, few pooled orders will find a match, so expect to pay for the discount.
4. **"Test three commission levels."** Splitting 20 riders three ways gives groups too small to compare, and unequal pay for equal work. Run at 10% and calculate the other two on the same orders.
5. **"Price is locked" and "waiting is paid."** These conflict unless someone else pays. Proposal: the first 10 minutes are free, then the restaurant pays if its food is late. The customer's price never moves.
6. **"Riders are independent."** Penalties, selfie checks, fixed prices and booked shifts all look like control. The Supreme Court has already found delivery riders to be regular employees in one case. Get legal advice before recruiting.
7. **"Insurer handles larger claims."** Only if a policy exists. Lalamove and Grab reportedly include up to ₱20,000 cover, so customers will expect it.
8. **"Support GCash and Maya."** Take payment for the delivery only. GCash fees on a ₱350 meal are about ₱8.74, more than our whole commission. The restaurant should collect the food money itself.

## Decisions I need

| # | Decision | My recommendation |
|---|---|---|
| 1 | Restaurant fee per order | Yes, ₱15, tested in the interviews |
| 2 | Rider commission | 10%, one level for everyone |
| 3 | Minimum rider pay per trip | ₱55, plus ₱2 a minute after 10 minutes waiting |
| 4 | Who handles the food money | The restaurant. We handle the delivery fee only |
| 5 | Rider supply | Approve 20, about 7 per meal peak, with an hourly guarantee |
| 6 | Pilot area | You choose. It needs 10 willing restaurants within 5 km |
| 7 | Where the code lives | A new private repository |

On decision 7: this repository holds a lending app. Delivery customers, riders and loan records should not share code, a database or a brand. Separately, the test file here does not run, because it imports an `app` package that was not uploaded. I left the lending files alone.

## Conditions before real customers

Phase 1 can start on your approval, using sandbox payments and invented data. Real deliveries should wait for the lawyer's answers on courier authority and rider status, an insurance policy, and at least 6 of 10 restaurants agreeing to the fee.
