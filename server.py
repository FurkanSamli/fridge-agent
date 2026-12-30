"""MCP server: the tools the agent can use to look into and change the fridge."""

import json
import os
from datetime import date
from pathlib import Path

from mcp.server.mcpserver import MCPServer

FRIDGE_FILE = Path(os.environ.get("FRIDGE_FILE", "fridge.json"))

# Things we assume are always in the kitchen, so they never count as missing.
STAPLES = {"salt", "pepper", "oil", "water", "sugar"}

mcp = MCPServer("fridge")


def load() -> dict[str, str]:
    """Return the fridge as {item name: expiry date as YYYY-MM-DD}."""
    if not FRIDGE_FILE.exists():
        return {}
    return json.loads(FRIDGE_FILE.read_text())


def save(fridge: dict[str, str]) -> None:
    FRIDGE_FILE.write_text(json.dumps(fridge, indent=2))


def days_left(expires: str) -> int:
    return (date.fromisoformat(expires) - date.today()).days


@mcp.tool()
def show_fridge() -> str:
    """Show every item in the fridge and how many days are left until it expires."""
    fridge = load()
    if not fridge:
        return "The fridge is empty."
    lines = []
    for name, expires in sorted(fridge.items(), key=lambda item: item[1]):
        days = days_left(expires)
        lines.append(f"{name}: " + ("EXPIRED" if days < 0 else f"{days} days left"))
    return "\n".join(lines)


@mcp.tool()
def add_item(name: str, days_until_expiry: int) -> str:
    """Add one item to the fridge."""
    fridge = load()
    name = name.strip().lower()
    fridge[name] = date.fromordinal(date.today().toordinal() + days_until_expiry).isoformat()
    save(fridge)
    return f"Added {name}."


@mcp.tool()
def remove_item(name: str) -> str:
    """Remove one item from the fridge, for example because the user has used it up."""
    fridge = load()
    name = name.strip().lower()
    if name not in fridge:
        return f"PROBLEM: {name} is not in the fridge."
    del fridge[name]
    save(fridge)
    return f"Removed {name}."


@mcp.tool()
def check_recipe(ingredients: list[str]) -> str:
    """Check that all ingredients of a recipe are in the fridge and not expired.

    Use exactly the item names that show_fridge returns.
    """
    fridge = load()
    problems = []
    for name in (i.strip().lower() for i in ingredients):
        if name in STAPLES:
            continue
        if name not in fridge:
            problems.append(f"{name} is not in the fridge")
        elif days_left(fridge[name]) < 0:
            problems.append(f"{name} is expired")
    if not ingredients:
        problems.append("the ingredient list is empty")
    if problems:
        return "PROBLEM: " + "; ".join(problems)
    return "OK. Name only these ingredients in your answer: " + ", ".join(ingredients)


if __name__ == "__main__":
    mcp.run()
