"""Signing up and logging in (crud.py and controllers.py)."""
import pytest

from controllers import login_signup
from crud import authenticate_user, get_user_by_email, get_user_details, register_user


def test_new_user_is_saved(session):
    user_id = register_user("borin@example.com", "secret", session)
    user = get_user_details(int(user_id), session)
    assert user.email == "borin@example.com"


def test_password_is_never_stored_as_text(session):
    register_user("borin@example.com", "secret", session)
    assert b"secret" not in get_user_by_email("borin@example.com", session).password


def test_same_email_cannot_register_twice(session):
    register_user("borin@example.com", "secret", session)
    assert register_user("borin@example.com", "other", session) == "500"


def test_database_still_works_after_a_failed_registration(session):
    register_user("borin@example.com", "secret", session)
    register_user("borin@example.com", "other", session)
    assert register_user("elara@example.com", "secret", session) != "500"


@pytest.mark.parametrize("email, password, expected", [
    ("borin@example.com", "wrong", "401"),
    ("nobody@example.com", "secret", "404"),
])
def test_wrong_login_gives_the_right_code(session, email, password, expected):
    register_user("borin@example.com", "secret", session)
    assert authenticate_user(email, password, session) == expected


def test_unknown_user_is_none(session):
    assert get_user_by_email("nobody@example.com", session) is None
    assert get_user_details(99, session) is None


def test_first_login_signs_up_and_second_login_finds_the_same_user(session):
    first = login_signup("borin@example.com", "secret", session)
    second = login_signup("borin@example.com", "secret", session)
    assert first is not None
    assert first == second


def test_wrong_password_is_refused(session):
    login_signup("borin@example.com", "secret", session)
    assert login_signup("borin@example.com", "wrong", session) is None


@pytest.mark.xfail(strict=True, reason="Known bug: usernames must be unique, and both people are called 'sam'")
def test_same_name_at_two_email_providers(session):
    assert login_signup("sam@gmail.com", "secret", session) is not None
    assert login_signup("sam@yahoo.com", "secret", session) is not None


def test_very_long_password_does_not_crash(session):
    login_signup("borin@example.com", "x" * 100, session)
