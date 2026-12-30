import html
import re
from settings import settings


def get_words(text: str) -> set:
    """
    Return the different words in a text, without the very common ones.
    """
    return set(re.findall(r"[a-z0-9]+", text.lower())) - settings.common_words


def get_title(doc) -> str:
    """
    Return the most exact heading a rule was under in its book.
    """
    title = doc.metadata.get("Subsection") or doc.metadata.get("Section") or doc.metadata.get("Chapter") or "Untitled"
    title = html.unescape(title)
    return title.capitalize() if title.isupper() else title


def get_game_name(system: str) -> str:
    """
    Turn "blades_in_the_dark" into "Blades in the Dark".
    """
    small_words = {"in", "of", "the"}
    words = system.replace("_and_", "_&_").split("_")
    return " ".join(word if word in small_words else word.capitalize() for word in words)


def find_sources(answer: str, docs: list) -> dict:
    """
    Choose the rules that share the most words with the answer. Return their titles for each game.
    """
    answer_words = get_words(answer)
    if not answer_words:
        return {}

    # A comparison shares its words between several games: ask for less, and show only the best rule of each
    several_games = len({doc.metadata["system"] for doc in docs}) > 1
    least_share = 0.08 if several_games else 0.15
    most_rules = 1 if several_games else 3

    scores = {}
    for doc in docs:
        shared = len(answer_words & get_words(doc.page_content))
        if shared >= 4 and shared / len(answer_words) >= least_share:
            scores.setdefault(doc.metadata["system"], []).append((shared, get_title(doc)))

    sources = {}
    for system, rules in scores.items():
        rules.sort(key=lambda rule: rule[0], reverse=True)
        best = rules[0][0]
        titles = [title for shared, title in rules if shared >= best * 0.7]
        sources[system] = list(dict.fromkeys(titles))[:most_rules]  # Remove repeats, keep the order
    return sources


def add_sources(answer: str, docs: list) -> str:
    """
    Return the answer with its sources below it, or unchanged if there are none.
    """
    lines = [
        f"- {get_game_name(system)}: {', '.join(titles)}"
        for system, titles in find_sources(answer, docs).items()
    ]
    if not lines:
        return answer
    return answer + "\n\n---\n**Rules used:**\n" + "\n".join(lines)