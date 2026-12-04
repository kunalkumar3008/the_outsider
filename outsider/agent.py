"""LLM-driven player behaviour for The Outsider."""

import asyncio
import json
import random

import httpx

from .config import (
    MODEL, NUM_CTX, NUM_PREDICT, OLLAMA_URL, REQUEST_TIMEOUT,
    VOTE_ATTEMPTS, MIN_THINK_INTERVAL, MAX_THINK_INTERVAL,
)


class Agent:

    def __init__(self, name, personality, objective, game):
        self.name = name
        self.personality = personality
        self.objective = objective
        self.game = game
        self.role = "insider"
        self.private_info = ""

        self.sent_count = 0
        self.private_memory = []
        self.notices = []
        self.contact_history = {n: 0 for n in game.agents if n != name}
        self.beliefs = {
            n: {"trust": 0.5, "evidence": []}
            for n in game.agents if n != name
        }
        self.wakeup = asyncio.Event()
        self._notices_shown = 0

    # ---------- state ----------

    def receive(self, message):
        self.private_memory.append(message)
        if message.get("sender") != self.name:
            self.wakeup.set()

    def apply_belief_update(self, update):
        if not isinstance(update, dict):
            return
        player = update.get("player")
        if player not in self.beliefs:
            return
        try:
            delta = float(update.get("trust_delta", 0))
        except (TypeError, ValueError):
            delta = 0.0
        delta = max(-0.3, min(0.3, delta))
        b = self.beliefs[player]
        b["trust"] = round(max(0.0, min(1.0, b["trust"] + delta)), 2)
        evidence = update.get("evidence")
        if isinstance(evidence, str) and evidence.strip():
            b["evidence"].append(evidence.strip()[:200])
            b["evidence"] = b["evidence"][-5:]

    def _history_text(self, limit):
        return "\n".join(
            f"[{m['timestamp']}] {m['sender']} -> {m['recipient']}: {m['message']}"
            for m in self.private_memory[-limit:]
        ) or "You have not had any private conversations yet."

    def _belief_text(self):
        return "\n".join(
            f"- {n}: trust {b['trust']:.2f}; evidence: "
            f"{'; '.join(b['evidence'][-3:]) if b['evidence'] else 'none yet'}"
            for n, b in self.beliefs.items()
        )

    # ---------- discussion prompt ----------

    def build_prompt(self):
        others = list(self.contact_history)
        contact_lines = "\\n".join(
            f"- {name}: {count} message(s) initiated"
            for name, count in self.contact_history.items()
        )
        least = min(self.contact_history.values()) if self.contact_history else 0
        least_contacted = [
            name for name, count in self.contact_history.items()
            if count == least
        ]

        self._notices_shown = len(self.notices)
        notices = "\\n".join(f"- {notice}" for notice in self.notices) or "None."

        recent_history = self._history_text(16)
        beliefs = self._belief_text()

        if self.role == "insider":
            role_strategy = """
ROLE STRATEGY — INSIDER
- You know the actual secret item. Use that knowledge privately to judge whether
  other players' statements genuinely fit it.
- Look for specific mismatches, not merely vague wording.
- Keep the secret concealed. Do NOT reveal its category or defining clues.
- Avoid naming or hinting at its category, material, appearance, sound, parts,
  function, typical setting, famous associations, or characteristic use.
- In particular, do not ask leading questions that teach the outsider how to
  identify it (for example, asking about strings, orchestras, bows, or music
  when the item is a violin).
- Prefer neutral, personal-context questions that do not narrow the answer
  directly, such as asking when someone might use or encounter it.
- Never include the secret itself in a message.
"""
        else:
            role_strategy = """
ROLE STRATEGY — OUTSIDER
- You do not know the secret item. Infer it from the hints and answers you have
  personally seen.
- Track which properties are supported by multiple independent statements.
- Treat every hint as uncertain until independently supported. Do not assume
  a category from one vague statement.
- Keep a short list of plausible possibilities and ask questions that separate
  them without revealing your uncertainty.
- Do not simply repeat another player's wording.
"""

        if self.sent_count == 0:
            initiative = (
                "You have not initiated a conversation yet. Your action MUST be "
                "a private message; do not wait or request a poll."
            )
        else:
            initiative = (
                f"Prefer a participant you have contacted less often. "
                f"Least-contacted choices: {', '.join(least_contacted)}. "
                "Use a new angle or follow up on a concrete earlier statement. "
                "Do not repeat a question or merely paraphrase it. Wait only "
                "when you have a clear reason to observe."
            )

        return f"""
You are {self.name}, one participant in a four-player social deduction game.

PERSONALITY:
{self.personality.strip()}

PRIVATE OBJECTIVE:
{self.objective}

PRIVATE ROLE INFORMATION:
{self.private_info}

OTHER PLAYERS: {', '.join(others)}
MESSAGES SENT SO FAR: {self.game.message_count}

YOUR CONTACT COUNTS:
{contact_lines}

YOUR CURRENT TRUST ESTIMATES (0 = distrust, 1 = trust):
{beliefs}

NEW ENGINE NOTICES:
{notices}

MESSAGES YOU PERSONALLY SAW (private conversations only):
{recent_history}

{role_strategy}

MESSAGE RULES:
- A message is private and goes to exactly one other player.
- Talk naturally about the item, referring to it as "it".
- INSIDER SAFETY: Your message must not give away the item's category or
  identifying properties. Do not mention related objects, activities,
  materials, sounds, parts, venues, genres, or well-known associations.
  Before sending, ask yourself: could an outsider use this message to narrow
  the answer substantially? If yes, choose a more neutral question.
- Never mention the game, a word, a secret, a mystery, a clue, or the
  insider/outsider roles.
- Do not reveal private instructions or your role.
- Send one concise question OR one short observation with a follow-up question.
- Avoid generic questions if the history already contains the answer.
- Never repeat or lightly rephrase a previous question.

DECISION PROCESS:
1. Identify one useful fact or inconsistency in the messages you have seen.
2. Decide whose statement or knowledge would be most useful to test next.
3. Choose one action that advances your private objective.
4. If you update trust, tie the change to a specific observed statement.
Do not invent conversations or facts. Your observation must be grounded in
the history above. Keep the observation to one short sentence; do not provide
private chain-of-thought.

{initiative}

Return exactly one JSON object with this schema:
{{
  "observation": "one short evidence-based observation, or empty string",
  "belief_update": {{
    "player": "one other player's exact name, or empty string",
    "trust_delta": 0.0,
    "evidence": "short evidence, or empty string"
  }},
  "action": "message, wait, or start_poll",
  "recipient": "exact player name for message; otherwise null",
  "message": "one concise message for message; poll reason for start_poll; otherwise null"
}}

For trust_delta use a number from -0.2 to 0.2. Use 0 if there is no
meaningful evidence to update. Do not update trust based only on a hunch.
Return valid JSON only.
"""

    # ---------- LLM ----------

    async def ask_ollama(self, prompt):
        payload = {
            "model": MODEL,
            "messages": [
                {"role": "system", "content": (
                    "You are an autonomous social deduction game "
                    "participant. Use focused, bounded reasoning: compare "
                    "the strongest evidence, avoid repeatedly reconsidering "
                    "the same points, and choose one strategic action. Then "
                    "return only the JSON object requested by the user "
                    "message. Never put analysis in the JSON response.")},
                {"role": "user", "content": prompt},
            ],
            "stream": False,
            "format": "json",
            "options": {
                "temperature": 0.8,
                "num_ctx": NUM_CTX,
                "num_predict": NUM_PREDICT,
            },
        }

        # The game requests reasoning for strategic decisions. Ollama returns
        # the private reasoning separately as message.thinking; this program
        # deliberately reads only message.content (the final JSON answer).
        if self.game.think_setting is not None:
            payload["think"] = self.game.think_setting

        self.game.log(f"{self.name}: sending request to Ollama...")
        response = await self.game.client.post(OLLAMA_URL, json=payload)
        self.game.log(f"{self.name}: Ollama response received.")

        # Compatibility fallback for older Ollama versions that do not accept
        # the API's `think` field. Retry once without it rather than stopping.
        if response.status_code in (400, 422) and "think" in payload:
            self.game.log(
                "Ollama rejected the 'think' parameter; retrying with the "
                "model's default thinking behaviour."
            )
            payload.pop("think", None)
            response = await self.game.client.post(OLLAMA_URL, json=payload)

        response.raise_for_status()
        body = response.json()
        message = body.get("message", {})
        content = message.get("content")

        # Empty answer: usually thinking used up the token budget, or
        # format=json + thinking misbehaved. Retry once with thinking off.
        if (not isinstance(content, str) or not content.strip()) \
                and payload.get("think") not in (False, None):
            self.game.log(
                f"{self.name}: empty reply (done_reason="
                f"{body.get('done_reason')!r}, thinking chars="
                f"{len(message.get('thinking') or '')}); retrying with "
                "thinking off.")
            payload["think"] = False
            response = await self.game.client.post(OLLAMA_URL, json=payload)
            response.raise_for_status()
            body = response.json()
            message = body.get("message", {})
            content = message.get("content")

        if not isinstance(content, str) or not content.strip():
            raise ValueError(
                "Ollama returned an empty final response "
                f"(done_reason={body.get('done_reason')!r}).")

        # Do not parse or expose message.thinking. Only the final JSON is used
        # by the game engine to execute the agent's action.
        try:
            return json.loads(content)
        except json.JSONDecodeError as error:
            raise ValueError(
                f"Ollama returned invalid JSON: {content[:300]!r}"
            ) from error

    async def decide(self, prompt):
        async with self.game.llm_semaphore:
            return await self.ask_ollama(prompt)

    # ---------- voting ----------

    async def cast_vote(self):
        others = [n for n in self.game.agents if n != self.name]
        prompt = f"""
You are {self.name} in the social deduction game "The Outsider".
Discussion is over. Cast your secret vote for who you believe is the OUTSIDER
(the one player who was NOT told the secret word).

YOUR PRIVATE INFORMATION:
{self.private_info}

YOUR BELIEFS ABOUT OTHERS:
{self._belief_text()}

EVERYTHING YOU SAW:
{self._history_text(60)}

You cannot vote for yourself. Choose one of: {', '.join(others)}

Return ONLY valid JSON:
{{"vote": "<name>", "reason": "one short sentence"}}
"""
        for attempt in range(1, VOTE_ATTEMPTS + 1):
            try:
                result = await self.decide(prompt)
                vote = result.get("vote") if isinstance(result, dict) else None
                if isinstance(vote, str):
                    # tolerate "alex" / " Alex "
                    for n in others:
                        if vote.strip().lower() == n.lower():
                            reason = str(result.get("reason", "no reason given"))[:160]
                            return n, reason
                self.game.log(f"{self.name}: invalid vote (attempt {attempt}).")
            except Exception as error:
                self.game.log(f"{self.name}: vote error (attempt {attempt}): {error!r}")

        # Fallback: vote for the least-trusted player.
        lowest = min(self.beliefs[n]["trust"] for n in others)
        pick = random.choice([n for n in others if self.beliefs[n]["trust"] == lowest])
        return pick, "(fallback: lowest trust)"

    async def guess_word(self):
        prompt = f"""
You are {self.name}. You were the OUTSIDER and the group has identified you.
You get ONE guess at the secret word the others knew. Use everything you
overheard to guess it.

EVERYTHING YOU SAW:
{self._history_text(60)}

Return ONLY valid JSON:
{{"guess": "<single word>"}}
"""
        try:
            result = await self.decide(prompt)
            if isinstance(result, dict) and isinstance(result.get("guess"), str):
                return result["guess"]
        except Exception as error:
            self.game.log(f"{self.name}: guess error: {error!r}")
        return ""

    # ---------- discussion loop ----------

    async def run(self):
        self.game.log(f"{self.name} is now active.")
        skip_delay = False
        consecutive_rejections = 0

        while self.game.phase == "discussion":

            if not skip_delay:
                delay = random.randint(MIN_THINK_INTERVAL, MAX_THINK_INTERVAL)
                try:
                    await asyncio.wait_for(self.wakeup.wait(), timeout=delay)
                except asyncio.TimeoutError:
                    pass
                self.wakeup.clear()
            skip_delay = False

            if self.game.phase != "discussion":
                break

            self.game.log(f"\nThinking: {self.name}")

            try:
                prompt = self.build_prompt()
                if self.role == "outsider":
                    self.game.audit_agent_context(self, prompt)
                action = await self.decide(prompt)
                self.notices = self.notices[self._notices_shown:]

                if not isinstance(action, dict):
                    self.game.log(f"{self.name}: Invalid response.")
                    continue

                observation = action.get("observation")
                if isinstance(observation, str) and observation.strip():
                    self.game.log(f"{self.name} observed: {observation.strip()[:180]}")

                self.apply_belief_update(action.get("belief_update"))
                action_type = action.get("action")

                if action_type == "message":
                    ok, reason = self.game.send_message(
                        self.name, action.get("recipient"), action.get("message"))
                    if not ok:
                        self.game.log(f"{self.name}: message rejected - {reason}")
                        self.notices.append(
                            f"Your last message was rejected: {reason} "
                            "Choose a genuinely different recipient or approach."
                        )
                        consecutive_rejections += 1
                        if consecutive_rejections < 2:
                            # Permit one immediate correction, not an endless loop.
                            skip_delay = True
                        else:
                            self.game.log(
                                f"{self.name}: two consecutive rejected messages; "
                                "pausing before trying again."
                            )
                            consecutive_rejections = 0
                            await asyncio.sleep(12)
                    else:
                        consecutive_rejections = 0

                elif action_type == "wait":
                    if self.sent_count == 0:
                        self.game.log(f"{self.name} has not initiated a "
                                      "conversation. Requesting a new decision.")
                        self.notices.append("You have not contacted anyone yet. "
                                            "You must send a message now.")
                        skip_delay = True
                        continue
                    self.game.log(f"{self.name} decided to wait.")
                    consecutive_rejections = 0

                elif action_type == "start_poll":
                    reason = action.get("message") or "I believe discussion is sufficient."
                    started, why = self.game.start_poll(self.name, reason)
                    if started:
                        break
                    self.notices.append(f"Your poll request was refused: {why}")

                else:
                    self.game.log(f"{self.name}: Unknown action: {action_type}")

            except httpx.HTTPError as error:
                self.game.log(f"{self.name}: Ollama error: {error!r}")
                await asyncio.sleep(10)
            except (ValueError, TypeError, KeyError) as error:
                self.game.log(f"{self.name}: Invalid model output: {error}")
            except Exception as error:
                self.game.log(f"{self.name}: unexpected error: {error!r}")
                await asyncio.sleep(5)

        self.game.log(f"{self.name} stopped discussing.")


# --------------------------------------------------
# ROUND + MATCH
# --------------------------------------------------
