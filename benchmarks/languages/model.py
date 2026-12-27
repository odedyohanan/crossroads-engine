"""An invented life in the engine's step-model format. All numbers are made up; it exists only to be timed.

Savings (x, in months of spending) and monthly balance (b), plus two switches: borrowed (f) and cut costs (d).
"""


def start(p, data):
    return {"x": 12.0, "b": p["usual"], "f": 0.0, "d": 0.0}


def luck(t, p, data):
    return {"income": ("normal", 0.0, 1.0), "prices": ("normal", 0.0, 1.0), "client_lost": ("event", p["chance"])}


def step(t, dt, state, choice, luck, p, data):
    x, b, f, d = state["x"], state["b"], state["f"], state["d"]
    if choice == "borrow":
        x, f = x + p["loan"], f * 0 + 1
    elif choice == "cut":
        x, d = x - p["one_off"], d * 0 + 1
    flow = 0.7 * b + f * p["return"] + d * p["saved"]
    return {
        "x": (x + 3 * flow - p["price_sd"] * luck["prices"]).clip(-1, 48),
        "b": (p["usual"] + (b - p["usual"]) * p["keep"] + p["income_sd"] * luck["income"]
              - luck["client_lost"] * p["share"] * (1 + b)).clip(-1, 1),
        "f": f, "d": d,
    }  # fmt: skip


def failed(state, p):
    return {"broke": state["x"] <= 0}
