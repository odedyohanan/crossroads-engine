"""The hidden world of the coffee shop test: what really happens each month. An invented shop, in the form that backward.py solves.

Nothing here may reach `lookback`: it gets only the story that shop.py writes.
"""

import numpy as np


def start(p, data):
    return {"cash": p["cash"], "demand": 1.0, "renovated": 0, "evenings": 0, "cakes": 0}


def luck(t, p, data):
    return {"drift": ("normal", 0, p["drift"]), "rival": ("event", p["rival"])}


def month(state, p):
    """Sales by day, sales in the evening, and all costs, for one month."""
    day = state["demand"] * (p["sales"] * (1 + p["lift"] * state["renovated"]) + p["cake_sales"] * state["cakes"])
    evening = p["evening_sales"] * state["demand"] * state["evenings"]
    costs = {
        "ingredients": p["share"] * (day + evening),
        "wages": p["wages"] + p["evening_wages"] * state["evenings"],
        "rent": p["rent"] + 0 * day,
        "other": p["other"] + p["evening_other"] * state["evenings"],
        "owner": p["owner"] + 0 * day,
        "loan": p["repayment"] * state["renovated"],
    }
    return day, evening, costs


def step(t, dt, state, choice, luck, p, data):
    state = dict(state)
    for option, name in (("renovate.yes", "renovated"), ("evenings.yes", "evenings"), ("cakes.yes", "cakes")):
        if choice == option:
            state[name] = np.ones_like(state[name])
    day, evening, costs = month(state, p)
    spent = p["counter"] if choice == "cakes.yes" else 0  # paid at once from the cash
    state["cash"] = state["cash"] + day + evening - sum(costs.values()) - spent
    state["demand"] = state["demand"] * np.exp(luck["drift"]) * np.where(luck["rival"] > 0.5, 1 - p["rival_takes"], 1.0)
    return state


def failed(state, p):
    return {"cash_gone": state["cash"] <= 0}
