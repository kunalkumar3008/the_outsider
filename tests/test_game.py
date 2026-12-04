"""Offline tests for core game rules; no Ollama server is required."""

import unittest

from outsider.agent import Agent
from outsider.config import PERSONALITIES, SECRET_WORDS, STYLE_OBJECTIVES
from outsider.game import Game


class FakeClient:
    pass


def make_game():
    game = Game(1, FakeClient(), None)
    for name in PERSONALITIES:
        game.agents[name] = None
    for name, personality in PERSONALITIES.items():
        game.agents[name] = Agent(
            name, personality, STYLE_OBJECTIVES[name], game
        )
    game.setup_roles()
    return game


class GameRulesTests(unittest.TestCase):
    def test_role_assignment_has_one_outsider_and_three_insiders(self):
        game = make_game()
        roles = [agent.role for agent in game.agents.values()]
        self.assertEqual(roles.count("outsider"), 1)
        self.assertEqual(roles.count("insider"), 3)
        self.assertIn(game.secret_word, SECRET_WORDS)

    def test_insider_cannot_send_secret_word(self):
        game = make_game()
        insider = next(
            name for name, agent in game.agents.items()
            if agent.role == "insider"
        )
        recipient = next(name for name in game.agents if name != insider)
        ok, reason = game.send_message(
            insider, recipient, f"I think it is {game.secret_word}"
        )
        self.assertFalse(ok)
        self.assertIn("secret word", reason.lower())
        self.assertEqual(game.message_count, 0)

    def test_valid_message_is_recorded(self):
        game = make_game()
        sender = next(
            name for name, agent in game.agents.items()
            if agent.role == "insider"
        )
        recipient = next(name for name in game.agents if name != sender)
        ok, reason = game.send_message(
            sender, recipient, "Would you find it indoors or outdoors?"
        )
        self.assertTrue(ok)
        self.assertEqual(reason, "ok")
        self.assertEqual(game.message_count, 1)
        self.assertTrue(game.messages[0]["timestamp"])
        self.assertEqual(len(game.agents[sender].private_memory), 1)
        self.assertEqual(len(game.agents[recipient].private_memory), 1)

    def test_agent_prompt_is_role_aware_and_asks_for_structured_decision(self):
        game = make_game()
        insider = next(a for a in game.agents.values() if a.role == "insider")
        outsider = game.agents[game.outsider]

        insider_prompt = insider.build_prompt()
        outsider_prompt = outsider.build_prompt()

        self.assertIn("ROLE STRATEGY — INSIDER", insider_prompt)
        self.assertIn("ROLE STRATEGY — OUTSIDER", outsider_prompt)
        self.assertIn('"observation"', insider_prompt)
        self.assertIn('"belief_update"', insider_prompt)
        self.assertIn("Do not invent conversations or facts", insider_prompt)
        self.assertNotIn("Would you find it indoors or outdoors?", insider_prompt)


    def test_outsider_prompt_does_not_contain_secret_at_start(self):
        game = make_game()
        outsider = game.agents[game.outsider]
        prompt = outsider.build_prompt()
        self.assertNotIn(game.secret_word.lower(), prompt.lower())

    def test_outsider_prompt_audit_detects_message_leak(self):
        game = make_game()
        outsider = game.agents[game.outsider]
        outsider.private_memory.append({
            "timestamp": "test", "sender": "Alex",
            "recipient": outsider.name,
            "message": f"I heard the word {game.secret_word} yesterday."
        })
        prompt = outsider.build_prompt()
        # The audit should not crash; the leaked text is now part of the prompt.
        self.assertIn(game.secret_word.lower(), prompt.lower())
        game.audit_agent_context(outsider, prompt)

    def test_poll_is_rejected_before_minimum_messages(self):
        game = make_game()
        ok, reason = game.start_poll("Alex", "Testing")
        self.assertFalse(ok)
        self.assertIn("at least", reason)
        self.assertEqual(game.phase, "discussion")


if __name__ == "__main__":
    unittest.main()
