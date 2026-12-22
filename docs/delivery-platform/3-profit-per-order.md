# 3. Profit per order

**Result: the brief as written loses money at 8%, 10% and 12%.** Run `python3 model/profit_model.py` to see every line and change any input.

## As briefed (pesos per order)

| | 8% | 10% | 12% |
|---|---|---|---|
| Average delivery price | 63.92 | 63.92 | 63.92 |
| **Our commission** | **5.11** | **6.39** | **7.67** |
| Payment fees and cash handling | 1.27 | 1.27 | 1.27 |
| Transfer to rider, weekly | 0.42 | 0.42 | 0.42 |
| Top-up to the ₱55 trip minimum | 1.30 | 1.73 | 2.17 |
| Waiting pay we cannot bill | 0.60 | 0.60 | 0.60 |
| Insurance | 2.00 | 2.00 | 2.00 |
| Small claims | 2.00 | 2.00 | 2.00 |
| Pooling credits | 0.48 | 0.48 | 0.48 |
| Support | 1.30 | 1.30 | 1.30 |
| SMS and maps | 1.50 | 1.50 | 1.50 |
| Promos | 3.00 | 3.00 | 3.00 |
| Percentage tax | 0.15 | 0.19 | 0.23 |
| **Total cost** | **14.02** | **14.50** | **14.98** |
| **Profit per order** | **-8.91** | **-8.11** | **-7.31** |

Raising commission does not fix it. Even with no promos at all, 10% still loses ₱5.11.

## Proposed changes

1. Charge the restaurant a flat ₱15 per order, shown before booking.
2. Limit promos to ₱1 per order on average.
3. Pay riders weekly without a fee. Daily payouts cost us about ₱2 more per order.
4. Do not process the food money.
5. Give the whole surge amount to the rider.

| | 8% | 10% | 12% |
|---|---|---|---|
| Our income | 20.11 | 21.39 | 22.67 |
| Total cost | 12.70 | 13.18 | 13.66 |
| **Profit per order** | **7.41** | **8.21** | **9.01** |
| Rider receives per order | 60.10 | 59.26 | 58.42 |

At 10%, the fee must be at least ₱6.40 to cover the cost of each order. The gap between 8% and 12% is only ₱1.60 to us, so I recommend 10%.

## If the estimates are wrong (10% commission)

| Change | As briefed | Proposed |
|---|---|---|
| Claims double | -10.11 | 6.21 |
| Insurance costs ₱5, not ₱2 | -11.11 | 5.21 |
| Riders are paid daily | -10.19 | 6.13 |
| 80% of pooled orders find a match, not 35% | -7.23 | 9.09 |

## Fixed costs

About ₱145,000 a month: operations lead ₱45,000, two support staff ₱50,000, engineer ₱40,000, hosting and tools ₱10,000. At ₱8.21 per order, covering that takes about **590 orders a day**. The pilot target is 80.

## Rider income after fuel (10% commission)

Fuel is about ₱11 a trip. The Metro Manila minimum of ₱755 a day is about ₱94 an hour.

| Situation | Per hour online |
|---|---|
| 40 orders a day, 20 riders for 8 hours | ₱12 |
| **80 orders a day, 20 riders for 8 hours** | **₱24** |
| 160 orders a day, 20 riders for 8 hours | ₱48 |
| 64 meal-peak orders, 7 riders for 6 hours | ₱73 |

A rider needs about 2 orders an hour to match the minimum wage. Guaranteeing ₱94 an hour in booked peak shifts costs about ₱53,000 over 60 days, and more if orders come unevenly. Maintenance, load and instalments are not deducted here, so real income is lower.

## Where the inputs come from

| Input | Value | Basis |
|---|---|---|
| Direct prices | ₱59 / ₱69 / ₱79 by distance | Proposed, near reported Lalamove prices |
| Gateway fees | GCash 2.23%, Maya 1.79%, QR Ph 1.34%, plus VAT | [HitPay comparison](https://hitpayapp.com/ph/payment-gateway-fees-philippines), 2026. Confirm with the provider |
| Payout transfer | ₱10 | [PayMongo blog](https://www.paymongo.com/blog/maya-vs-gcash-vs-paymongo-for-business) |
| Petrol | ₱75/L, within ₱59.30 to ₱81.35 | [BusinessWorld, 21 Dec 2026](https://bworldonline.com/economy/2026/12/21/802682/fuel-prices-set-to-retreat-by-up-to-p3-25-per-liter-ahead-of-christmas/) |
| Minimum wage | ₱755 a day | [Philstar, 27 Sep 2026](https://www.philstar.com/metro/2026/09/27/2559226/p60-ncr-wage-hike-takes-effect) |
| Everything else | See GUESS in the calculator | My estimates: order mix, pooled match rate, claims, insurance, support, promos |

The model assumes we are below the VAT threshold and taxed only on our own income, not on the full delivery fee. If an accountant says otherwise, rerun it. Fuel is counted per order, which slightly understates rider income on pooled trips.
