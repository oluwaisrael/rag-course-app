import pytest

from agent import Tutor
from solver import calculate
from tests.fakes import FakeClient, call_turn, text_turn

NOTE = {"text": "Drop ties in the sign test.",
        "metadata": {"course": "STA323", "filename": "w1.pdf", "page": 4}}


def tutor(turns, **changes):
    client = FakeClient(turns)
    parts = {"search_notes": lambda q: [NOTE], "calculate": calculate,
             "search_wikipedia": lambda q: None, **changes}
    return Tutor(client, "fake", **parts), client


def test_searches_then_calculates_then_answers():
    model_turn = call_turn(("search_notes", {"query": "sign test"}))
    agent, client = tutor([
        model_turn,
        call_turn(("calculate", {"code": "binom_pmf(3, 10, 0.5)"})),
        text_turn("Ties are dropped [S1]. The probability is 0.117."),
    ])
    answer = agent.ask("Explain the sign test")
    assert [s["tool"] for s in answer.steps] == ["search_notes", "calculate"]
    assert "0.117" in answer.steps[1]["output"]["output"]
    assert answer.sources[0]["title"] == "STA323 / w1.pdf, page 4"
    sent = client.requests[1]["contents"]
    assert sent[1] is model_turn  # signature preserved
    assert sent[2].parts[0].function_response.id == "c0"


def test_made_up_citations_are_removed():
    agent, _ = tutor([call_turn(("search_notes", {"query": "x"})),
                      text_turn("Real [S1]. Fake [S9]. Mixed [S1, S7].")])
    assert agent.ask("q").text == "Real [S1]. Fake . Mixed [S1]."


def test_stops_after_max_steps_and_must_answer():
    loop = [call_turn(("search_notes", {"query": "x"})) for _ in range(3)]
    agent, client = tutor(loop + [text_turn("Best I can do.")], max_steps=3)
    assert agent.ask("q").text == "Best I can do."
    mode = client.requests[-1]["config"].tool_config.function_calling_config.mode
    assert mode.value == "NONE"
    assert "best answer" in client.requests[-1]["contents"][-1].parts[-1].text


def test_a_silent_model_is_replaced():
    client = FakeClient([text_turn(""), text_turn("Hello.")])
    agent = Tutor(client, ["one", "two"], lambda q: [], calculate, lambda q: None)
    assert agent.ask("q").model == "two"


def test_broken_tool_is_reported_to_the_model():
    def broken(query):
        raise OSError("disk")
    agent, _ = tutor([call_turn(("search_notes", {"query": "x"}), ("nonsense", {})),
                      text_turn("Sorry.")], search_notes=broken)
    answer = agent.ask("q")
    assert "disk" in answer.steps[0]["output"]["error"]
    assert "no tool" in answer.steps[1]["output"]["error"]


def test_history_is_sent():
    agent, client = tutor([text_turn("ok")])
    agent.ask("and now?", [{"role": "user", "content": "a"}, {"role": "assistant", "content": "b"}])
    assert [c.role for c in client.requests[0]["contents"]] == ["user", "model", "user"]


def test_empty_answer_is_an_error():
    agent, _ = tutor([text_turn("")])
    with pytest.raises(RuntimeError):
        agent.ask("q")


def test_confidence_is_read_and_hidden():
    agent, _ = tutor([text_turn("The answer is $$x$$\n\nCONFIDENCE: 85")])
    answer = agent.ask("q")
    assert (answer.text, answer.confidence) == ("The answer is $$x$$", 85)
    agent, _ = tutor([text_turn("It is 0.18.\n**CONFIDENCE: 70%**")])
    answer = agent.ask("q")
    assert (answer.text, answer.confidence) == ("It is 0.18.", 70)


def test_run_reports_steps_as_they_happen():
    agent, _ = tutor([call_turn(("search_notes", {"query": "x"})), text_turn("Done.")])
    assert [kind for kind, _ in agent.run("q")] == ["step", "answer"]
