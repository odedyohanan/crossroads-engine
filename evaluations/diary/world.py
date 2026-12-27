"""The hidden world of the diary test: what really happens in each week of training. An invented runner, in the form that backward.py solves.

Nothing here may reach `lookback`: it gets only the story and the diary that runner_life.py writes.
"""

import numpy as np


def start(p, data):
    return {"wear": p["base"], "strain": 0.0, "club": 0, "shoes": 0, "sprained": 0}


def luck(t, p, data):
    return {"form": ("normal", 0, p["form"]), "sprain": ("event", p["sprain"])}


def load(state, p):
    """Load on the shin in a usual week, where 1 is that of the first weeks."""
    distance = np.where(state["club"] > 0.5, p["club_km"] * p["club_load"], p["km"]) / p["km"]
    return distance * np.where(state["shoes"] > 0.5, p["shoe_load"], 1) * np.where(state["sprained"] > 0.5, p["sprain_load"], 1)


def step(t, dt, state, choice, luck, p, data):
    state = dict(state)
    for option, name in (("club.yes", "club"), ("shoes.yes", "shoes")):  # giving up the gymnastics changes nothing
        if choice == option:
            state[name] = np.ones_like(state[name])
    state["wear"] = state["wear"] + p["pace"] * (p["base"] * load(state, p) * np.exp(state["strain"]) - state["wear"])
    state["strain"] = state["strain"] + luck["form"]
    state["sprained"] = np.maximum(state["sprained"], luck["sprain"])
    return state


def failed(state, p):
    return {"fracture": state["wear"] >= 1}
