import pytest

from trackrecord.checker import SHOW_WORKING, calculate, disagreements, question_problems


def question(text="What is 45 out of 60 as a percentage?", expression="45/60*100", answer=75.0, **extra):
    return {"text": text, "expression": expression, "answer": answer, **extra}


@pytest.mark.parametrize("expression, value", [("45/60*100", 75), ("-(2+3)*4", -20), ("1/3", 0.33)])
def test_calculates(expression, value):
    assert calculate(expression) == value


@pytest.mark.parametrize("expression", [
    "__import__('os').system('ls')", "9**9**9", "True", "'a'*9", "1/0", "", None, "(" * 500, "1e400", "x", "9" * 199,
])
def test_refuses_anything_else(expression):
    with pytest.raises(ValueError):
        calculate(expression)


@pytest.mark.parametrize("questions, code", [
    ([question(answer=40)], "wrong_answer"), ([question(answer="75")], "wrong_answer"),
    ([question(answer=float("nan"))], "wrong_answer"), ([question(answer=True)], "wrong_answer"),
    ([question(answer=10**400)], "wrong_answer"),
    ([question(expression="open('x')")], "bad_calculation"), ([question(text="hi")], "bad_text"),
    ([None], "bad_text"), ([], "wrong_count"), ("nonsense", "wrong_count"),
])
def test_bad_work_is_named(questions, code):
    assert question_problems(questions, 1, [])[0]["code"] == code


def test_good_work_repeats_and_working():
    assert question_problems([question()], 1, []) == []
    assert question_problems([question(), question()], 2, [])[0]["code"] == "repeated"
    assert question_problems([question()], 1, [SHOW_WORKING])[0]["code"] == "no_working"
    assert question_problems([question(working="45/60*100 = 75")], 1, [SHOW_WORKING]) == []


def test_blind_solutions():
    assert disagreements([75], [question()]) == []
    assert disagreements([70], [question()]) == [1]
    assert disagreements(["75"], [question()]) is None
    assert disagreements([75, 1], [question()]) is None
