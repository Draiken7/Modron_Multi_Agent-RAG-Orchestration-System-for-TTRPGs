"""Choosing and showing the rules behind an answer (sources.py)."""
import pytest
from langchain_core.documents import Document

from sources import add_sources, find_sources, get_game_name, get_title

ANSWER = "A creature takes 1d6 Bludgeoning damage for every 10 feet it fell, up to 20d6, and lands Prone."


def rule(title, text, game="dungeons_and_dragons"):
    return Document(page_content=text, metadata={"system": game, "Section": title})


FALLING = rule("Falling [Hazard]", "A creature that falls takes 1d6 Bludgeoning damage for every 10 feet it fell, "
                                   "to a maximum of 20d6. It lands Prone.")
DRUIDCRAFT = rule("Druidcraft", "Whispering to the spirits of nature, you create a harmless effect within 30 feet.")
HELPING = rule("ROLLING THE DICE", "Say how you help and make a roll. If you succeed, give your ally +1d.", "lasers_and_feelings")


def test_only_the_rule_behind_the_answer_is_shown():
    assert find_sources(ANSWER, [DRUIDCRAFT, FALLING]) == {"dungeons_and_dragons": ["Falling [Hazard]"]}


def test_each_game_gets_its_own_sources():
    answer = ANSWER + " In Lasers & Feelings, say how you help, make a roll, and if you succeed give your ally +1d."
    assert find_sources(answer, [HELPING, FALLING]) == {
        "lasers_and_feelings": ["Rolling the dice"], "dungeons_and_dragons": ["Falling [Hazard]"],
    }


def test_a_heading_is_not_repeated():
    assert find_sources(ANSWER, [FALLING, FALLING]) == {"dungeons_and_dragons": ["Falling [Hazard]"]}


def test_never_more_than_three_per_game():
    docs = [rule(f"Copy {number}", FALLING.page_content) for number in range(6)]
    assert len(find_sources(ANSWER, docs)["dungeons_and_dragons"]) == 3


@pytest.mark.parametrize("answer", [
    "Hello! I'm doing great, thank you. Which rules can I help you with today?",
    "I do not have the rules for that game in my database.",
    "",
])
def test_no_sources_for_greetings_and_unknown_rules(answer):
    assert add_sources(answer, [FALLING, DRUIDCRAFT]) == answer


def test_sources_are_added_below_the_answer():
    text = add_sources(ANSWER, [FALLING])
    assert text.startswith(ANSWER)
    assert text.endswith("**Rules used:**\n- Dungeons & Dragons: Falling [Hazard]")


@pytest.mark.parametrize("system, name", [
    ("dungeons_and_dragons", "Dungeons & Dragons"),
    ("blades_in_the_dark", "Blades in the Dark"),
    ("pathfinder", "Pathfinder"),
])
def test_game_names(system, name):
    assert get_game_name(system) == name


def test_most_exact_heading_is_used():
    doc = Document(page_content="", metadata={"Chapter": "Teamwork", "Section": "Maneuvers", "Subsection": "Assist"})
    assert get_title(doc) == "Assist"
    assert get_title(Document(page_content="", metadata={"Section": "Lasers &amp; Feelings"})) == "Lasers & Feelings"
    assert get_title(Document(page_content="")) == "Untitled"
