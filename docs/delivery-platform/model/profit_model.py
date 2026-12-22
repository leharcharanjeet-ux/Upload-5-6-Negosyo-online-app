"""Planning model: profit per order, rider pay per hour, pilot budget.

Run:  python3 profit_model.py
All money is in Philippine pesos. "GUESS" marks a number with no public source;
replace it with interview answers or a written quote before relying on it.
"""
from copy import deepcopy

BASE = {
    # Prices: (share of orders, direct price). GUESS mix, prices set near ~49 + 6/km
    "zones": {"A 0-2 km": (0.35, 59), "B 2-3.5 km": (0.40, 69), "C 3.5-5 km": (0.25, 79)},
    "pooled_discount": 0.20,      # GUESS
    "pooled_share": 0.30,         # GUESS: orders where customer picks Pooled
    "pool_match_rate": 0.35,      # GUESS: pooled orders that really share a trip
    "trip_floor": 55,             # proposed minimum rider payout per trip
    "service_fee": 0,             # flat fee per order paid by the restaurant
    # Payment mix (GUESS) and rates (reported gateway rates + 12% VAT)
    "pay_mix": {"gcash": (0.40, 0.0223 * 1.12), "maya": (0.15, 0.0179 * 1.12),
                "qrph": (0.15, 0.0134 * 1.12), "cash": (0.30, 0.0)},
    "cash_handling": 1.00,        # GUESS per cash order
    "payout_fee": 10, "orders_per_payout": 24,  # weekly payout, 4 orders/day x 6 days
    "insurance": 2.00,            # GUESS until an insurer quotes
    "claim_rate": 0.008, "claim_cost": 250,     # GUESS, self-paid small claims
    "credit_rate": 0.08, "credit_cost": 20,     # GUESS, pooled promise broken
    "contact_rate": 0.06, "contact_cost": 21.7, # GUESS, 10 min at P130/hour
    "sms_maps": 1.50,             # GUESS
    "promo": 3.00,                # GUESS
    "waiting_absorbed": 0.60,     # GUESS: waiting pay we cannot bill
    "sales_tax": 0.03,            # assumes non-VAT; accountant must confirm
}


def per_order(c, commission):
    """Average result per order: dict of income and cost lines."""
    p, m, disc = c["pooled_share"], c["pool_match_rate"], c["pooled_discount"]
    avg = sum(s * price for s, price in c["zones"].values())
    fee = avg * (1 - p * disc)
    top_up = 0.0
    for share, price in c["zones"].values():
        pooled = price * (1 - disc)
        alone = lambda x: max(0, c["trip_floor"] - x * (1 - commission))
        shared = max(0, c["trip_floor"] - 2 * pooled * (1 - commission)) / 2
        top_up += share * ((1 - p) * alone(price) + p * (1 - m) * alone(pooled) + p * m * shared)
    billed = fee + c["service_fee"]
    income = fee * commission + c["service_fee"]
    cost = {
        "payment fees": sum(s * r for s, r in c["pay_mix"].values()) * billed
                        + c["pay_mix"]["cash"][0] * c["cash_handling"],
        "rider payout transfer": c["payout_fee"] / c["orders_per_payout"],
        "rider minimum top-up": top_up,
        "unbilled waiting pay": c["waiting_absorbed"],
        "insurance": c["insurance"],
        "small claims": c["claim_rate"] * c["claim_cost"],
        "pooling credits": p * c["credit_rate"] * c["credit_cost"],
        "support": c["contact_rate"] * c["contact_cost"],
        "SMS and maps": c["sms_maps"],
        "promos": c["promo"],
        "percentage tax": c["sales_tax"] * income,
    }
    return {"fee": fee, "income": income, "cost": cost, "total_cost": sum(cost.values()),
            "profit": income - sum(cost.values()),
            "rider_per_order": fee * (1 - commission) + top_up}


def changed(**kw):
    c = deepcopy(BASE)
    c.update(kw)
    return c


PROPOSED = changed(service_fee=15, promo=1.00, trip_floor=55)
FUEL_PER_TRIP = 6 / 40 * 75       # GUESS: 6 km incl. pickup, 40 km/L, P75/L
MIN_WAGE_HOUR = 755 / 8           # NCR daily minimum wage / 8


def rider_hourly(orders_per_day, riders, hours, rider_per_order):
    return orders_per_day / (riders * hours) * (rider_per_order - FUEL_PER_TRIP)


BUDGET = [  # (item, amount, once or 3 months) all GUESS until quoted
    ("Operations lead, 3 months x 45,000", 135_000),
    ("Two support/dispatch staff, 3 months x 25,000 each", 150_000),
    ("Part-time engineer to review code and be on call, 3 months x 40,000", 120_000),
    ("Lawyer, permits, company and tax set-up", 150_000),
    ("Independent security test", 80_000),
    ("Insurance minimum premium", 50_000),
    ("Loaned insulated bags and rider kits, 20 x 1,500", 30_000),
    ("Hosting, monitoring, SMS, maps, app store, 3 months x 10,000", 30_000),
    ("Onboarding, training, printing, test phones", 60_000),
]


def main():
    line = lambda *a: print(" | ".join(str(x) for x in a))
    f = lambda x: f"{x:.2f}"
    levels = (0.08, 0.10, 0.12)
    for name, c in (("YOUR BRIEF AS WRITTEN", BASE), ("PROPOSED CHANGE", PROPOSED)):
        rs = [per_order(c, x) for x in levels]
        print(f"\n== {name} ==")
        line("line", "8%", "10%", "12%")
        line("average delivery price", *(f(r["fee"]) for r in rs))
        line("our income", *(f(r["income"]) for r in rs))
        for k in rs[0]["cost"]:
            line("  " + k, *(f(r["cost"][k]) for r in rs))
        line("total variable cost", *(f(r["total_cost"]) for r in rs))
        line("PROFIT PER ORDER", *(f(r["profit"]) for r in rs))
        line("rider gets per order", *(f(r["rider_per_order"]) for r in rs))
    print("\n== SENSITIVITY at 10% (brief | proposed) ==")
    tests = {
        "base": {}, "no promos": {"promo": 0}, "claims double": {"claim_rate": 0.016},
        "insurance P5": {"insurance": 5}, "nobody pays cash": {"pay_mix": {"gcash": (0.6, .0223*1.12),
            "maya": (.2, .0179*1.12), "qrph": (.2, .0134*1.12), "cash": (0, 0)}},
        "daily rider payout": {"orders_per_payout": 4}, "no trip minimum": {"trip_floor": 0},
        "80% of pooled orders matched": {"pool_match_rate": 0.8},
    }
    for k, v in tests.items():
        b, p = deepcopy(BASE), deepcopy(PROPOSED)
        b.update(v); p.update(v)
        line(k, f(per_order(b, .1)["profit"]), f(per_order(p, .1)["profit"]))
    for x in levels:
        lo, hi = 0.0, 100.0
        while hi - lo > .001:
            mid = (lo + hi) / 2
            lo, hi = (lo, mid) if per_order(changed(service_fee=mid, promo=1), x)["profit"] > 0 else (mid, hi)
        print(f"break-even service fee at {x:.0%}, promos P1: {hi:.2f}")
    b, p = per_order(BASE, .1), per_order(PROPOSED, .1)
    print("\n== FOOD MONEY: GCash fee on a P350 meal ==", f(350 * .0223 * 1.12))
    print("\n== RIDER PER HOUR AFTER FUEL, 80 orders/day, 10% ==")
    print("fuel per trip", f(FUEL_PER_TRIP), "minimum wage/hour", f(MIN_WAGE_HOUR))
    r = p["rider_per_order"]
    for o in (40, 80, 160, 300):
        print(o, "orders, 20 riders x 8h:", f(rider_hourly(o, 20, 8, r)))
    peak = 64
    print("64 peak orders, 7 riders x 6 peak hours:", f(rider_hourly(peak, 7, 6, r)))
    print("orders/hour needed for minimum wage:", f(MIN_WAGE_HOUR / (r - FUEL_PER_TRIP)))
    short = max(0, MIN_WAGE_HOUR - rider_hourly(peak, 7, 6, r)) * 42
    print("guarantee top-up per day:", f(short), " 60 days:", f(short * 60))
    print("\n== PILOT BUDGET ==")
    orders = 60 * 80
    rows = BUDGET + [("Rider hourly guarantee, 60 days", round(short * 60))]
    for k, v in rows: line(k, f"{v:,}")
    sub = sum(v for _, v in rows)
    line("subtotal", f"{sub:,}"); line("contingency 15%", f"{sub*.15:,.0f}")
    line("TOTAL", f"{sub*1.15:,.0f}")
    print("order result over 4,800 orders: brief", f"{b['profit']*orders:,.0f}", "proposed", f"{p['profit']*orders:,.0f}")
    fixed = 45_000 + 50_000 + 40_000 + 10_000
    print("monthly fixed", f"{fixed:,}", "orders/day to cover it, proposed:", f(fixed / p["profit"] / 30))


if __name__ == "__main__":
    main()
