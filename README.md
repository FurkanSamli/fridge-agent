# Fridge Agent

A simple project to learn how to build an agentic system with an MCP server. It uses Qwen3
running locally through Ollama.

The agent looks into a (fake) fridge, suggests a dish and checks that the ingredients are really
there and not expired.

- `server.py`: MCP server with four tools (show fridge, add item, remove item, check recipe)
- `agent.py`: the agent loop, which asks the model, runs the tools it wants and asks again
- `evaluate.py`: 15 small test scenarios

## Run it

Needs Python 3.10+ and [Ollama](https://ollama.com).

```
ollama pull qwen3:8b
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

python agent.py "I bought eggs (10 days) and milk (1 day)"
python agent.py "What can I cook tonight?"
python evaluate.py
```

## Result

`qwen3:8b` passed 15 of 15 scenarios in one run. The result can change from run to run, and the
checks are simple: some answers that passed were still a bit odd when I read them.
