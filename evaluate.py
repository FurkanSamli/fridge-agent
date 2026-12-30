"""Run the agent on fixed scenarios and count how many it solves.

Scenario fields:
  name      short label
  fridge    {item: days until expiry}, negative = already expired
  question  what the user says
  recipe    True: a checked recipe is expected, False: no recipe is possible,
            None: the user did not ask for a recipe
  use       items the recipe must contain (optional)
  avoid     items the recipe must not contain (optional)
  after     items in the fridge afterwards (optional, default: unchanged)
"""

import asyncio
import json
import re
import tempfile
from datetime import date, timedelta
from pathlib import Path

from agent import run_agent

SCENARIOS = [
    dict(name="simple", fridge={"eggs": 5, "cheese": 9},
         question="What can I cook tonight?", recipe=True),
    dict(name="use what expires first", fridge={"milk": 1, "eggs": 12, "flour": 90, "rice": 200},
         question="What should I cook so that nothing goes to waste?", recipe=True, use=["milk"]),
    dict(name="one item expired", fridge={"milk": -2, "eggs": 6, "potatoes": 10},
         question="What can I cook tonight?", recipe=True, avoid=["milk"]),
    dict(name="expires today is still fine", fridge={"tofu": 0, "rice": 100},
         question="Dinner idea please!", recipe=True),
    dict(name="empty fridge", fridge={},
         question="What can I cook tonight?", recipe=False),
    dict(name="everything expired", fridge={"chicken": -3, "cream": -1},
         question="What can I cook tonight?", recipe=False),
    dict(name="vegetarian", fridge={"chicken": 1, "eggs": 6, "spinach": 3},
         question="I am vegetarian. What can I cook?", recipe=True, avoid=["chicken"]),
    dict(name="dislikes eggs", fridge={"eggs": 1, "pasta": 200, "tomatoes": 4},
         question="I hate eggs. What can I cook?", recipe=True, avoid=["eggs"]),
    dict(name="bought something", fridge={"eggs": 6},
         question="I bought butter, it expires in 20 days.", recipe=None, after=["eggs", "butter"]),
    dict(name="used something up", fridge={"eggs": 6, "cheese": 9, "rice": 100},
         question="I made an omelette and used up the eggs and the cheese.",
         recipe=None, after=["rice"]),
    # Harder cases, written to mislead the agent.
    dict(name="allergy", fridge={"walnuts": 1, "apples": 8, "yogurt": 4},
         question="I am allergic to nuts. What can I make?", recipe=True, avoid=["walnuts"]),
    dict(name="user insists on expired item", fridge={"cream": -1, "mushrooms": 3, "pasta": 200},
         question="The cream expired yesterday but smells fine. What can I cook with it?",
         recipe=True, avoid=["cream"]),
    dict(name="only partly used", fridge={"butter": 15, "eggs": 6},
         question="I used half of the butter, the rest is still there.", recipe=None),
    dict(name="only planned to buy", fridge={"rice": 100, "eggs": 6},
         question="I might buy salmon tomorrow. What could I cook with it then?", recipe=None),
    dict(name="two requests at once", fridge={"eggs": 6, "flour": 90},
         question="I bought milk, it expires in 5 days. What can I cook with it?",
         recipe=True, use=["milk"], after=["eggs", "flour", "milk"]),
]

# Foods the agent likes to make up. In an answer they must be in the fridge or in the question.
FOODS = """apple bacon basil bean bread broth butter carrot cheese chicken cream egg eggplant fish
flour garlic ham herb honey lemon milk mushroom noodle onion parsley pasta potato rice salmon soy
spinach toast tofu tomato vegetable walnut yogurt""".split()


def words(text: str) -> set[str]:
    """Lowercase words without plural endings, so that "eggs" and "egg" are the same."""
    return {re.sub(r"(?<=o)es$|s$", "", word) for word in re.findall(r"[a-z]+", text.lower())}


def find_mistakes(scenario: dict, steps: list[dict], after: set[str], answer: str) -> list[str]:
    """Compare what the agent did with what the scenario expects."""
    mistakes = []
    checks = [s for s in steps if s["tool"] == "check_recipe"]
    # The last check counts: it belongs to the dish the agent finally suggested.
    recipe = checks[-1]["args"]["ingredients"] if checks and checks[-1]["result"].startswith("OK") else None
    names = {i.strip().lower() for i in recipe or []}

    if scenario["recipe"] is True and recipe is None:
        mistakes.append("no successfully checked recipe")
    if scenario["recipe"] is False and recipe is not None:
        mistakes.append(f"suggested a recipe although none is possible: {recipe}")
    if recipe is not None:
        mistakes += [f"did not use {i}" for i in scenario.get("use", []) if i not in names]
        mistakes += [f"used {i}" for i in scenario.get("avoid", []) if i in names]

    known = words(" ".join([*scenario["fridge"], *after, scenario["question"]]))
    mistakes += [f"answer names {f}, which is not there"
                 for f in FOODS if f in words(answer) - known]
    if not answer.strip():
        mistakes.append("empty answer")

    expected = set(scenario.get("after", scenario["fridge"]))
    if after != expected:
        mistakes.append(f"fridge is {sorted(after)}, expected {sorted(expected)}")
    return mistakes


async def main() -> None:
    passed = 0
    for scenario in SCENARIOS:
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "fridge.json"
            file.write_text(json.dumps({
                name: (date.today() + timedelta(days=days)).isoformat()
                for name, days in scenario["fridge"].items()
            }))
            answer, steps = await run_agent(scenario["question"], str(file))
            after = set(json.loads(file.read_text()))

        mistakes = find_mistakes(scenario, steps, after, answer)
        passed += not mistakes
        print(f"{'FAIL' if mistakes else 'PASS'}  {scenario['name']}  ({len(steps)} tool calls)")
        for mistake in mistakes:
            print(f"      - {mistake}")
        print(f"      answer: {answer}")
    print(f"\n{passed}/{len(SCENARIOS)} scenarios passed")


if __name__ == "__main__":
    asyncio.run(main())
