"""Each of Modron's workers on its own, with fake AI replies (graph_nodes.py)."""
from types import SimpleNamespace

import pytest

import src.graph.graph_nodes as nodes
from src.graph.graph_state import GameMasterState
from src.schema import SystemChoices

DND = SystemChoices["dungeons_and_dragons"]
BLADES = SystemChoices["blades_in_the_dark"]
CRASH = RuntimeError("Gemini is overloaded")


def state(**values):
    return GameMasterState(**{"user_query": "How do I grapple?", **values})


def grade(passed, feedback=""):
    return SimpleNamespace(passed=passed, feedback=feedback)


class FakeDB:
    """Remembers which search was used."""
    def __init__(self, found=("a rule",)):
        self.found, self.searches = list(found), []

    def retrieve(self, search_queries, target_systems, **options):
        self.searches.append(("one game", search_queries, target_systems))
        return self.found

    def get_unfiltered_top_k(self, query, active_systems):
        self.searches.append(("every game", query, active_systems))
        return self.found

    def format_docs_with_metadata(self, docs):
        return " + ".join(docs)


# --- Router -----------------------------------------------------------------------------
def test_router_returns_the_game_and_counts_the_attempt(chain, games):
    router = nodes.RouterNode(chain(SimpleNamespace(system=[DND], clean_query="grapple")), games)
    assert router(state()) == {"guessed_systems": ["dungeons_and_dragons"], "clean_query": "grapple",
                               "phase_1_retries": 1, "phase_1_feedback": ""}


def test_router_without_a_game_says_multiple(chain, games):
    router = nodes.RouterNode(chain(SimpleNamespace(system=[], clean_query="help")), games)
    assert router(state())["guessed_systems"] == ["multiple"]


def test_router_is_told_the_history_and_the_critics_feedback(chain, games):
    fake = chain(SimpleNamespace(system=[DND], clean_query="grapple"))
    nodes.RouterNode(fake, games)(state(recent_history=["User: hi", "AI: hello"], phase_1_feedback="Wrong game"))
    assert fake.asked[0]["recent_history"] == "User: hi\nAI: hello"
    assert fake.asked[0]["feedback"] == "Wrong game"


def test_router_crash_counts_as_an_attempt(chain, games):
    """If it didn't, a broken model would make the graph loop forever."""
    result = nodes.RouterNode(chain(CRASH), games)(state(phase_1_retries=1))
    assert result["phase_1_retries"] == 2
    assert result["phase_1_passed"] is False


# --- Critics ----------------------------------------------------------------------------
@pytest.mark.parametrize("make, phase", [
    (lambda fake, games: nodes.RouterCriticNode(fake, games), "phase_1"),
    (lambda fake, games: nodes.GMCriticNode(fake), "phase_2"),
])
def test_critics_pass_reject_and_survive_a_crash(chain, games, make, phase):
    passed, feedback = f"{phase}_passed", f"{phase}_feedback"
    assert make(chain(grade(True, "old")), games)(state()) == {passed: True, feedback: ""}
    assert make(chain(grade(False, "Fix it")), games)(state()) == {passed: False, feedback: "Fix it"}
    assert make(chain(CRASH), games)(state())[passed] is False


def test_router_failsafe_keeps_a_chosen_game():
    failsafe = nodes.RouterFailSafeNode()
    assert failsafe(state(guessed_systems=["blades_in_the_dark"])) == {"guessed_systems": ["blades_in_the_dark"]}
    assert failsafe(state()) == {"guessed_systems": ["multiple"]}


# --- Search -----------------------------------------------------------------------------
def test_known_game_searches_only_that_game(games):
    db = FakeDB()
    result = nodes.RetrieverNode(games, db)(state(guessed_systems=["dungeons_and_dragons"], clean_query="grapple"))
    assert db.searches[0][0] == "one game"
    assert db.searches[0][2] == ["dungeons_and_dragons"]
    assert result == {"retrieved_context": "a rule", "retrieved_docs": ["a rule"]}


@pytest.mark.parametrize("guess", [[], ["multiple"]])
def test_unknown_game_searches_every_game_with_the_full_question(games, guess):
    db = FakeDB()
    nodes.RetrieverNode(games, db)(state(guessed_systems=guess))
    assert db.searches == [("every game", "How do I grapple?", games)]


def test_nothing_found_is_said_clearly(games):
    result = nodes.RetrieverNode(games, FakeDB(found=[]))(state())
    assert "no official rules" in result["retrieved_context"]


def test_expanded_keywords_are_used_in_the_search(games):
    db = FakeDB()
    nodes.RetrieverNode(games, db)(state(guessed_systems=["dungeons_and_dragons"], clean_query="grapple",
                                         expanded_keywords=["restrained"]))
    assert "restrained" in str(db.searches[0][1])


# --- Answers ----------------------------------------------------------------------------
def test_game_master_answers_and_counts_the_attempt(chain):
    assert nodes.GameMasterNode(chain("Make a check"))(state()) == {
        "draft_response": "Make a check", "phase_2_retries": 1,
    }


def test_game_master_and_summarizer_apologise_when_the_ai_fails(chain, games):
    game_master = nodes.GameMasterNode(chain(CRASH))(state(phase_2_retries=1))
    assert "error" in game_master["draft_response"]
    assert game_master["phase_2_retries"] == 2
    assert "rephrase" in nodes.SummarizerNode(chain(CRASH), games)(state())["draft_response"]


def test_summarizer_answers(chain, games):
    assert nodes.SummarizerNode(chain("Which game?"), games)(state()) == {"draft_response": "Which game?"}


def test_gm_failsafe_replaces_the_rejected_answer():
    assert "apologize" in nodes.GMFailSafeNode()(state(draft_response="Made-up rule"))["draft_response"]


# --- Memory -----------------------------------------------------------------------------
def turns(count):
    return [line for number in range(count) for line in (f"User: q{number}", f"AI: a{number}")]


def test_short_chat_is_kept_whole_without_asking_the_ai(chain):
    fake = chain("summary")
    result = nodes.MemoryNode(fake)(state(recent_history=turns(4), draft_response="Answer"))
    assert result["recent_history"] == turns(4) + ["User: How do I grapple?", "AI: Answer"]
    assert fake.asked == []


def test_sixth_turn_moves_the_oldest_into_the_summary(chain):
    fake = chain("They asked q0")
    result = nodes.MemoryNode(fake)(state(recent_history=turns(5), draft_response="Answer"))
    assert result["chat_summary"] == "They asked q0"
    assert len(result["recent_history"]) == 10
    assert result["recent_history"][0] == "User: q1"
    assert fake.asked[0]["new_lines"] == "User: q0\nAI: a0\n"


def test_failed_summary_keeps_the_old_one(chain):
    result = nodes.MemoryNode(chain(CRASH))(state(recent_history=turns(5), chat_summary="Old", draft_response="A"))
    assert result["chat_summary"] == "Old"


# --- Second chances ---------------------------------------------------------------------
def test_second_guess_adds_a_game(chain, games):
    node = nodes.SystemCANode(chain(SimpleNamespace(system=[BLADES])), games)
    result = node(state(guessed_systems=["dungeons_and_dragons"]))
    assert set(result["guessed_systems"]) == {"dungeons_and_dragons", "blades_in_the_dark"}


def test_second_guess_can_give_up(chain, games):
    node = nodes.SystemCANode(chain(SimpleNamespace(system=[SystemChoices["multiple"]])), games)
    assert node(state(guessed_systems=["dungeons_and_dragons"]))["guessed_systems"] == ["multiple"]


def test_only_new_keywords_are_added(chain):
    node = nodes.KeyExpansionNode(chain(SimpleNamespace(keywords=["grapple", "Restrained"])))
    assert node(state(clean_query="grapple rules")) == {"expanded_keywords": ["restrained"]}


def test_hyde_adds_words_but_never_an_unknown_game(chain, games):
    reply = SimpleNamespace(keywords=["restrained"], system=["blades_in_the_dark", "monopoly"])
    result = nodes.HyDENode(chain(reply), games)(state(clean_query="grapple rules"))
    assert set(result["clean_query"].split()) == {"grapple", "rules", "restrained"}
    assert result["guessed_systems"] == ["blades_in_the_dark"]


def test_second_chances_change_nothing_when_the_ai_fails(chain, games):
    before = state(guessed_systems=["dungeons_and_dragons"], clean_query="grapple", expanded_keywords=["old"])
    assert nodes.SystemCANode(chain(CRASH), games)(before) == {"guessed_systems": ["dungeons_and_dragons"]}
    assert nodes.KeyExpansionNode(chain(CRASH))(before) == {"expanded_keywords": ["old"]}
    assert nodes.HyDENode(chain(CRASH), games)(before) == {
        "guessed_systems": ["dungeons_and_dragons"], "clean_query": "grapple",
    }
