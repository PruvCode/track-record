import pytest

from trackrecord.agents import Author, Planner
from trackrecord.brains import ModelError


class Careless:
    """A model that ignores the numbers it was given and writes unusable work."""
    label = "test"

    def plan(self, goal):
        return {"grade": 1, "topic": "percentages", "count": 8}

    def write(self, spec, lessons):
        return [{"text": "What is ten percent of fifty?", "expression": "10% of 50"}] * spec["count"]


@pytest.mark.parametrize("goal, grade, count", [
    ("5 word problems on profit and loss for class 8", 8, 5), ("Grade 6: 4 questions on ratios", 6, 4),
    ("Class 7 percentages worksheet", 7, 8), ("Something on ratios", 1, 8),
])
def test_numbers_in_the_goal_beat_the_model(goal, grade, count):
    spec = Planner(None, Careless())._plan(goal)
    assert (spec["grade"], spec["count"]) == (grade, count)


def test_author_gives_up_instead_of_sending_bad_work():
    job = {"terms": {"spec": {"count": 1}, "checks": [], "lessons": []}}
    with pytest.raises(ModelError, match="could not write usable questions"):
        Author(None, Careless()).work(job)
