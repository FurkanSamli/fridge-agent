"""The harness: connects a language model to the fridge tools and runs the agent loop."""

import asyncio
import json
import os
import sys

from mcp import Client, MCPError, StdioServerParameters
from openai import AsyncOpenAI

# Default: a free local model through Ollama. Any OpenAI-compatible API works.
BASE_URL = os.environ.get("LLM_BASE_URL", "http://localhost:11434/v1")
API_KEY = os.environ.get("LLM_API_KEY", "ollama")
MODEL = os.environ.get("LLM_MODEL", "qwen3:8b")

MAX_STEPS = 8

SYSTEM_PROMPT = """You help the user decide what to cook with what is in their fridge.
- Always look into the fridge before you suggest a dish.
- Before you suggest a dish, check its ingredients with check_recipe.
  If the result is a PROBLEM, think of another dish and check again.
- Prefer items that expire soon.
- In your answer, name only ingredients from the recipe you checked. Never add others.
- If no dish is possible, say so honestly.
- Only add or remove items when the user says they bought or used up something.
- If the user only tells you what they bought or used, confirm it and do not suggest a dish.
- If the user bought something and also asks for a dish, do both: first add it, then suggest.
Answer in two or three sentences."""


def to_llm_tools(mcp_tools) -> list[dict]:
    """Translate the MCP tool descriptions into the format the LLM API expects."""
    return [
        {
            "type": "function",
            "function": {
                "name": tool.name,
                "description": tool.description,
                "parameters": tool.input_schema,
            },
        }
        for tool in mcp_tools
    ]


async def ask_llm(llm: AsyncOpenAI, messages: list[dict], tools: list[dict]):
    """Send the conversation to the model and return its reply.

    reply.content    -> text, if the model wants to answer
    reply.tool_calls -> list of tool calls, if the model wants to use tools (else None)
    """
    response = await llm.chat.completions.create(model=MODEL, messages=messages, tools=tools)
    return response.choices[0].message


async def run_tool(fridge: Client, call) -> dict:
    """Run one tool call on the MCP server. Errors become text, so the model can react."""
    name = call.function.name
    args = {}
    try:
        args = json.loads(call.function.arguments or "{}")
        result = await fridge.call_tool(name, args)
        text = "\n".join(block.text for block in result.content if block.type == "text")
    except (json.JSONDecodeError, MCPError) as error:
        text = f"PROBLEM: {error}"
    return {"tool": name, "args": args, "result": text}


async def agent_loop(llm, fridge, tools, question: str) -> tuple[str, list[dict]]:
    """Return the final answer and the list of all tool calls (steps)."""
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": question},
    ]
    steps = []

    for _ in range(MAX_STEPS):
        reply = await ask_llm(llm, messages, tools)
        if not reply.tool_calls:
            if reply.content and reply.content.strip():  # this is the final answer
                return reply.content, steps
            # Small models sometimes return nothing at all. Ask them to go on.
            messages.append({"role": "user", "content": "Please continue and answer my question."})
            continue

        messages.append(reply.model_dump(exclude_none=True))
        for call in reply.tool_calls:
            step = await run_tool(fridge, call)
            steps.append(step)
            messages.append({"role": "tool", "tool_call_id": call.id, "content": step["result"]})

    return "I gave up.", steps


async def run_agent(question: str, fridge_file: str = "fridge.json") -> tuple[str, list[dict]]:
    """Start the MCP server, connect to it and answer one question."""
    server = StdioServerParameters(
        command=sys.executable,
        args=[os.path.join(os.path.dirname(os.path.abspath(__file__)), "server.py")],
        env={"FRIDGE_FILE": os.path.abspath(fridge_file)},
    )
    llm = AsyncOpenAI(base_url=BASE_URL, api_key=API_KEY)
    async with Client(server) as fridge:
        tools = to_llm_tools((await fridge.list_tools()).tools)
        return await agent_loop(llm, fridge, tools, question)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit('Usage: python agent.py "What can I cook tonight?"')
    answer, steps = asyncio.run(run_agent(sys.argv[1]))
    for step in steps:
        print(f"  [{step['tool']}] {step['args']} -> {step['result']!r}")
    print(answer)
