"""Core rules and state for one game of The Outsider."""

import asyncio
import difflib
import random
import re
from collections import Counter

from .config import (
    BANNED_PATTERNS, MAX_CONTACT_GAP, MIN_MESSAGES_BEFORE_POLL,
    MAX_CONCURRENT_LLM_REQUESTS, SECRET_WORDS,
    REPEAT_SIMILARITY, REPEAT_WINDOW,
)
from .logging_utils import log, now


class Game:

    def __init__(self, round_no, client, think_setting):
        self.round_no = round_no
        self.client = client
        self.think_setting = think_setting
        self.phase = "discussion"          # discussion -> voting -> finished
        self.message_count = 0
        self.poll_requested_by = None
        self.poll_reason = None
        self.messages = []
        self.agents = {}
        self.llm_semaphore = asyncio.Semaphore(MAX_CONCURRENT_LLM_REQUESTS)

        # Engine-owned truth
        self.secret_word = None
        self.outsider = None

    def log(self, text):
        log(text)

    # ---------- setup ----------

    def setup_roles(self):
        self.secret_word = random.choice(SECRET_WORDS)
        self.outsider = random.choice(list(self.agents))
        for name, agent in self.agents.items():
            if name == self.outsider:
                agent.role = "outsider"
                agent.private_info = (
                    "You are the OUTSIDER. You were NOT told the secret word "
                    "that everyone else knows. Work out what it is from how "
                    "others talk, avoid saying anything that exposes your "
                    "ignorance, and cast suspicion elsewhere."
                )
                agent.objective = (
                    "Avoid being identified as the outsider, and deduce the "
                    "secret word."
                )
            else:
                agent.role = "insider"
                agent.private_info = (
                    f"The secret word is '{self.secret_word}'. Exactly one "
                    "other participant is the OUTSIDER and was not told it. "
                    "Find out who by asking questions only an insider could "
                    "answer. NEVER state the word itself: the outsider would "
                    "learn it (the engine will block messages containing it)."
                )
        self.log(f"[ENGINE] Round {self.round_no} | secret word: "
                 f"{self.secret_word} | outsider: {self.outsider}")

    def audit_agent_context(self, agent, prompt):
        """Debug audit: verify the outsider has not received the engine's word."""
        if agent.role != "outsider":
            return
        word = (self.secret_word or "").casefold()
        pattern = re.compile(rf"\b{re.escape(word)}\b") if word else None
        prompt_has_word = bool(pattern and pattern.search(prompt.casefold()))
        history_has_word = any(
            pattern and pattern.search(str(message.get("message", "")).casefold())
            for message in agent.private_memory
        )
        self.log(
            f"[INFO AUDIT] {agent.name} (outsider) | "
            f"secret in prompt: {'YES - CHECK FOR LEAK' if prompt_has_word else 'NO'} | "
            f"secret in received messages: "
            f"{'YES - MESSAGE LEAK' if history_has_word else 'NO'}"
        )

    # ---------- phase control ----------

    def start_poll(self, agent_name, reason):
        if self.phase != "discussion":
            return False, "Discussion phase is over."
        if self.message_count < MIN_MESSAGES_BEFORE_POLL:
            msg = (f"A poll needs at least {MIN_MESSAGES_BEFORE_POLL} messages "
                   f"in the game; only {self.message_count} so far.")
            self.log(f"{agent_name} requested a poll, but: {msg}")
            return False, msg
        self._enter_voting(agent_name, reason)
        return True, "ok"

    def force_poll(self, reason):
        if self.phase == "discussion":
            self._enter_voting("ENGINE", reason)

    def _enter_voting(self, who, reason):
        self.phase = "voting"
        self.poll_requested_by = who
        self.poll_reason = reason
        self.log("\n" + "=" * 55)
        self.log("VOTING PHASE STARTED")
        self.log(f"Requested by: {who}")
        self.log(f"Reason: {reason}")
        self.log("=" * 55)

    # ---------- messaging ----------

    def is_repetitive(self, sender, message):
        normalized = " ".join(message.lower().split())
        recent = [
            " ".join(m["message"].lower().split())
            for m in self.messages if m["sender"] == sender
        ][-REPEAT_WINDOW:]
        for old in recent:
            if normalized == old:
                return True
            if difflib.SequenceMatcher(None, normalized, old).ratio() >= REPEAT_SIMILARITY:
                return True
        return False

    def send_message(self, sender, recipient, message):
        """Returns (ok, reason). Counters change only on success."""
        if self.phase != "discussion":
            return False, "Discussion phase is over."
        if isinstance(recipient, str):
            by_lower = {n.lower(): n for n in self.agents}
            recipient = by_lower.get(recipient.strip().lower(), recipient)
        if (not isinstance(recipient, str) or sender not in self.agents
                or recipient not in self.agents):
            return False, f"'{recipient}' is not a valid participant."
        if sender == recipient:
            return False, "You cannot message yourself."
        if not isinstance(message, str) or not message.strip():
            return False, "Message was empty."

        message = message.strip()

        # Insiders may never say the word.
        if (self.agents[sender].role == "insider"
                and self.secret_word in message.lower()):
            return False, ("Your message contained the secret word. Insiders "
                           "must never state it. Rephrase without it.")

        lowered = message.lower()
        for pattern in BANNED_PATTERNS:
            if re.search(pattern, lowered):
                return False, (
                    "Too direct. Never refer to the game, the word, a "
                    "secret, a mystery, a clue, or who is an outsider or "
                    "insider. Just talk about the THING ITSELF and call it "
                    "'it'. Ask something like: 'Would you find it indoors "
                    "or outdoors?', 'Is it bigger than a person?', or "
                    "'What does it remind you of?'"
                )

        history = self.agents[sender].contact_history
        fewest = min(history.values())
        if history[recipient] >= fewest + MAX_CONTACT_GAP + 1:
            options = [n for n, c in history.items() if c == fewest]
            return False, (
                f"You have already talked to {recipient} much more than to "
                f"others. Message someone else first: {', '.join(options)}."
            )

        if self.is_repetitive(sender, message):
            return False, ("That message is too similar to one you already "
                           "sent. Ask something new or pick someone else.")

        event = {
            "sender": sender, "recipient": recipient,
            "message": message, "timestamp": now(),
        }
        self.messages.append(event)
        self.message_count += 1
        self.agents[sender].sent_count += 1
        self.agents[sender].contact_history[recipient] += 1
        self.agents[sender].receive(event)
        self.agents[recipient].receive(event)

        self.log(f"\n{sender} -> {recipient}")
        self.log(f'"{message}"')
        return True, "ok"

    # ---------- voting and resolution ----------

    async def run_voting(self):
        """Collect all votes (secret, simultaneous: nobody sees others' votes),
        resolve the round, return a result dict."""
        votes = {}
        reasons = {}
        for name, agent in self.agents.items():
            vote, reason = await agent.cast_vote()
            votes[name] = vote
            reasons[name] = reason
            self.log(f"{name} voted (hidden until all votes are in).")

        self.log("\n" + "-" * 55)
        self.log("VOTES REVEALED")
        for name, vote in votes.items():
            self.log(f"  {name} -> {vote}   ({reasons[name]})")

        tally = Counter(votes.values())
        top = max(tally.values())
        leaders = [n for n, c in tally.items() if c == top]
        accused = leaders[0] if len(leaders) == 1 else None

        self.log("Tally: " + ", ".join(f"{n}: {c}" for n, c in tally.most_common()))
        if accused:
            self.log(f"Accused: {accused}")
        else:
            self.log("The vote is tied - nobody is accused.")

        outsider_caught = accused == self.outsider
        guess = None
        guess_correct = False

        if outsider_caught:
            self.log(f"\n{self.outsider} was the OUTSIDER! "
                     "They get one guess at the secret word...")
            guess = await self.agents[self.outsider].guess_word()
            tokens = re.findall(r"[a-z]+", (guess or "").lower())
            guess_correct = bool(tokens) and tokens[-1] == self.secret_word
            self.log(f'{self.outsider} guesses: "{guess}" -> '
                     f"{'CORRECT' if guess_correct else 'wrong'}")

        insiders_win = outsider_caught and not guess_correct

        # ---- scoring ----
        scores = {n: 0 for n in self.agents}
        for name, vote in votes.items():
            if name == self.outsider:
                continue
            if vote == self.outsider:
                scores[name] += 1
            if insiders_win:
                scores[name] += 2
        if not insiders_win:
            scores[self.outsider] += 3

        self.phase = "finished"

        if insiders_win:
            outcome = "INSIDERS WIN - the outsider was caught and failed to guess the word."
        elif outsider_caught:
            outcome = "OUTSIDER WINS - caught, but guessed the secret word."
        else:
            outcome = "OUTSIDER WINS - escaped detection."

        self.log("\n" + "=" * 55)
        self.log(f"ROUND {self.round_no} RESULT: {outcome}")
        self.log(f"Secret word: {self.secret_word} | Outsider: {self.outsider}")
        self.log("Round scores: " + ", ".join(f"{n}: +{s}" for n, s in scores.items()))
        self.log("=" * 55)

        return {
            "scores": scores, "outcome": outcome, "accused": accused,
            "outsider": self.outsider, "secret_word": self.secret_word,
            "votes": votes, "guess": guess, "insiders_win": insiders_win,
        }


# --------------------------------------------------
# AGENT
# --------------------------------------------------
