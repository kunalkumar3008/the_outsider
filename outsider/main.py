"""Terminal entry point: run exactly one game of The Outsider."""

import asyncio

import httpx

from .agent import Agent
from .config import (
    MODEL, OLLAMA_BASE_URL, PERSONALITIES, REQUEST_TIMEOUT,
    MAX_DISCUSSION_MESSAGES, MAX_DISCUSSION_SECONDS,
    STYLE_OBJECTIVES, THINKING_MODE,
)
from .game import Game
from .logging_utils import log


async def play_game(client, think_setting):
    game = Game(1, client, think_setting)

    # Create all participant slots first so each Agent can see the full roster.
    for name in PERSONALITIES:
        game.agents[name] = None
    for name, personality in PERSONALITIES.items():
        game.agents[name] = Agent(
            name, personality, STYLE_OBJECTIVES[name], game
        )

    game.setup_roles()

    log("\n" + "#" * 55)
    log(f"THE OUTSIDER | Model: {MODEL}")
    log("#" * 55)

    tasks = [asyncio.create_task(agent.run()) for agent in game.agents.values()]
    started = asyncio.get_running_loop().time()

    try:
        while game.phase == "discussion":
            await asyncio.sleep(1)
            if game.message_count >= MAX_DISCUSSION_MESSAGES:
                game.force_poll(
                    f"Message limit ({MAX_DISCUSSION_MESSAGES}) reached."
                )
            elif asyncio.get_running_loop().time() - started > MAX_DISCUSSION_SECONDS:
                game.force_poll(
                    f"Time limit ({MAX_DISCUSSION_SECONDS}s) reached."
                )
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    result = await game.run_voting()
    log("\nFINAL RESULT")
    log(result["outcome"])
    log("Scores: " + ", ".join(
        f"{name}: {score}" for name, score in result["scores"].items()
    ))
    return result


async def resolve_thinking_setting(client):
    """Resolve THINKING_MODE against this model's advertised Ollama settings."""
    mode = THINKING_MODE.strip().lower()
    if mode == "off":
        return False
    if mode == "on":
        return True
    if mode == "auto":
        return None
    if mode not in {"low", "medium", "high", "max"}:
        raise ValueError(
            "THINKING_MODE must be 'low', 'medium', 'high', 'max', "
            "'on', 'off', or 'auto'."
        )

    try:
        response = await client.post(
            f"{OLLAMA_BASE_URL}/api/show", json={"model": MODEL}
        )
        response.raise_for_status()
        model_info = response.json()
        thinking_info = model_info.get("thinking") or {}
        values = thinking_info.get("values") or []
        default = thinking_info.get("default")

        if mode in values:
            log(f"Thinking mode: {mode}")
            return mode
        if True in values:
            log(f"Model does not advertise '{mode}' thinking; using think=true.")
            return True
        if default is not None:
            log(f"Model has no requested thinking level; using default: {default}")
            return default
        if "thinking" in (model_info.get("capabilities") or []):
            log(f"Model supports boolean thinking only; '{mode}' -> think=true.")
            return True

        log("Model exposes no thinking metadata; using Ollama's default.")
        return None
    except (httpx.HTTPError, ValueError, TypeError) as error:
        log(
            f"Could not inspect thinking settings ({error!r}); "
            "falling back to think=true."
        )
        return True


async def main():
    log("THE OUTSIDER - FOUR-AGENT SOCIAL DEDUCTION GAME")
    log(f"Model: {MODEL} | requested thinking mode: {THINKING_MODE}")
    log("One game per run. Press CTRL+C to stop.\n")

    async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT) as client:
        think_setting = await resolve_thinking_setting(client)
        await play_game(client, think_setting)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\\nGame manually interrupted.")
