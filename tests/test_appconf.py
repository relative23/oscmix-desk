"""The `[app]` section: whether the desktop app may look for a newer release."""

import pytest
from profile_desk import GOOD
from support import write_config

from oscmix_desk import profiles
from oscmix_desk.config import load_config
from oscmix_desk.errors import ConfigError


@pytest.mark.parametrize(("section", "updates"), [
    ("", True), ("[app]\n", True), ("[app]\nupdates = on\n", True),
    ("[app]\nupdates = off\n", False), ("[app]\nupdates = no\n", False)])
def test_the_app_may_look_for_a_release_until_the_file_says_no(tmp_path, section, updates):
    path = write_config(tmp_path / "routing.conf", GOOD + "\n" + section)
    assert load_config(path).updates is updates


@pytest.mark.parametrize(("line", "said"), [
    ("updates = weekly", "[app] updates: 'weekly'"),
    ("update = off", "[app]: unknown option(s) update (valid: updates)")])
def test_a_word_the_section_does_not_know_is_refused(tmp_path, line, said):
    path = write_config(tmp_path / "routing.conf", GOOD + "\n[app]\n" + line + "\n")
    with pytest.raises(ConfigError) as refused:
        load_config(path)
    assert said in str(refused.value)


def test_a_profile_inherits_the_word_and_may_not_say_one(tmp_path):
    path = write_config(tmp_path / "routing.conf", "[app]\nupdates = off\n")
    write_config(tmp_path / "profiles" / "one.conf", GOOD)
    write_config(tmp_path / "profiles" / "two.conf", GOOD + "\n[app]\nupdates = on\n")
    assert profiles.load_profile("one", path).updates is False
    with pytest.raises(ConfigError, match="take it out of the profile"):
        profiles.load_profile("two", path)
