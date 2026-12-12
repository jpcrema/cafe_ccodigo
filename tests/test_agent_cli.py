import argparse
import io
import os
import sys
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from strands.models import Model

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import agent_cli
from agent_cli import EXIT_COMMANDS, build_agent, main, parse_args, run_loop, validate_session_id


class FakeAgent:
    def __init__(self, error: Exception | None = None):
        self.calls = []
        self.error = error

    def __call__(self, text):
        self.calls.append(text)
        if self.error:
            raise self.error
        return f"eco: {text}"


class FakeModel(Model):
    def update_config(self, **model_config):
        pass

    def get_config(self):
        return {}

    async def structured_output(self, output_model, prompt, system_prompt=None, **kwargs):
        raise NotImplementedError
        yield

    async def stream(self, messages, tool_specs=None, system_prompt=None, **kwargs):
        yield {"messageStart": {"role": "assistant"}}
        yield {"contentBlockStart": {"start": {}}}
        yield {"contentBlockDelta": {"delta": {"text": f"resposta {len(messages)}"}}}
        yield {"contentBlockStop": {}}
        yield {"messageStop": {"stopReason": "end_turn"}}


def run_with_inputs(agent, inputs):
    out, err = io.StringIO(), io.StringIO()
    with patch("builtins.input", side_effect=inputs), redirect_stdout(out), redirect_stderr(err):
        run_loop(agent)
    return out.getvalue(), err.getvalue()


def main_with_inputs(argv, inputs, agent=None):
    out, err = io.StringIO(), io.StringIO()
    patches = [patch("builtins.input", side_effect=inputs)]
    if agent is not None:
        patches.append(patch.object(agent_cli, "build_agent", return_value=agent))
    with redirect_stdout(out), redirect_stderr(err):
        for p in patches:
            p.start()
        try:
            code = main(argv)
        finally:
            for p in patches:
                p.stop()
    return code, out.getvalue(), err.getvalue()


def is_exit_command(text):
    return text.strip().lower() in EXIT_COMMANDS


valid_inputs = st.text(min_size=1).filter(lambda s: s.strip() and not is_exit_command(s))
blank_inputs = st.text(alphabet=" \t\r\f\v", max_size=10)
exit_inputs = st.tuples(
    st.sampled_from(sorted(EXIT_COMMANDS)),
    st.lists(st.booleans(), min_size=4, max_size=4),
    st.text(alphabet=" \t", max_size=3),
    st.text(alphabet=" \t", max_size=3),
).map(lambda t: t[2] + "".join(c.upper() if up else c for c, up in zip(t[0], t[1] + [False])) + t[3])


# Feature: strands-cli-agent, Property 1: Entrada válida é encaminhada e respondida
@given(valid_inputs)
def test_valid_input_is_sent_and_answered(text):
    agent = FakeAgent()
    out, _ = run_with_inputs(agent, [text, EOFError()])
    assert agent.calls == [text.strip()]
    assert f"Agente: eco: {text.strip()}" in out


# Feature: strands-cli-agent, Property 2: Entrada em branco é ignorada
@given(blank_inputs)
def test_blank_input_is_ignored(text):
    agent = FakeAgent()
    with patch("builtins.input", side_effect=[text, EOFError()]) as fake_input, redirect_stdout(io.StringIO()):
        run_loop(agent)
    assert agent.calls == []
    assert fake_input.call_count == 2


# Feature: strands-cli-agent, Property 3: Exit_Command encerra o loop
@given(exit_inputs)
def test_exit_command_ends_loop(text):
    agent = FakeAgent()
    with patch("builtins.input", side_effect=[text, "não deveria ser lido"]) as fake_input, redirect_stdout(io.StringIO()):
        run_loop(agent)
    assert agent.calls == []
    assert fake_input.call_count == 1


# Feature: strands-cli-agent, Property 4: Exceção do agente não encerra o loop
@given(st.text(), st.sampled_from([RuntimeError, ValueError, ConnectionError, TimeoutError]))
def test_agent_exception_keeps_loop(message, error_type):
    agent = FakeAgent(error=error_type(message))
    with patch("builtins.input", side_effect=["oi", EOFError()]) as fake_input:
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            run_loop(agent)
    assert f"Erro: {message}" in err.getvalue()
    assert fake_input.call_count == 2


# Feature: strands-cli-agent, Property 5: Validação de Session_ID
@given(st.text(), st.sampled_from(["/", "\\"]), st.text())
def test_session_id_with_separator_is_rejected(before, separator, after):
    with pytest.raises(argparse.ArgumentTypeError):
        validate_session_id(before + separator + after)


@given(st.text().filter(lambda s: "/" not in s and "\\" not in s))
def test_session_id_without_separator_is_kept(value):
    assert validate_session_id(value) == value


# Feature: strands-cli-agent, Property 6: Persistência de ida e volta
@settings(max_examples=20, deadline=None)
@given(st.lists(st.text(alphabet="abcdefghij ", min_size=1).filter(str.strip), min_size=1, max_size=3))
def test_session_round_trip(tmp_path_factory, inputs):
    session_dir = str(tmp_path_factory.mktemp("sessions"))
    os.environ.setdefault("OPENAI_API_KEY", "dummy")
    first = build_agent("teste", session_dir)
    first.model = FakeModel()
    for text in inputs:
        first(text)

    second = build_agent("teste", session_dir)
    assert len(first.messages) == 2 * len(inputs)
    assert second.messages == first.messages


def test_parse_args_defaults():
    args = parse_args([])
    assert args.session == "default"
    assert args.session_dir == "./sessions"


def test_parse_args_values():
    args = parse_args(["--session", "trabalho", "--session-dir", "/tmp/x"])
    assert args.session == "trabalho"
    assert args.session_dir == "/tmp/x"


def test_main_rejects_invalid_session_id():
    with pytest.raises(SystemExit) as exc, redirect_stderr(io.StringIO()) as err:
        main(["--session", "a/b"])
    assert exc.value.code != 0
    assert "Session_ID inválido" in err.getvalue()


def test_main_fails_when_session_dir_is_a_file(tmp_path):
    target = tmp_path / "arquivo"
    target.write_text("")
    code, _, err = main_with_inputs(["--session-dir", str(target)], [])
    assert code == 1
    assert str(target) in err


@pytest.mark.skipif(os.geteuid() == 0, reason="root ignora permissões")
def test_main_fails_when_session_dir_is_not_writable(tmp_path):
    target = tmp_path / "somente_leitura"
    target.mkdir(mode=0o500)
    try:
        code, _, err = main_with_inputs(["--session-dir", str(target)], [])
    finally:
        target.chmod(0o700)
    assert code == 1
    assert str(target) in err


def test_main_shows_welcome_and_session(tmp_path):
    code, out, _ = main_with_inputs(["--session", "estudos", "--session-dir", str(tmp_path)], ["sair"], FakeAgent())
    assert code == 0
    assert "'sair', 'exit' ou 'quit'" in out
    assert "Sessão: estudos" in out


@pytest.mark.parametrize("ending", ["sair", EOFError(), KeyboardInterrupt()])
def test_main_exits_cleanly(tmp_path, ending):
    code, out, _ = main_with_inputs(["--session-dir", str(tmp_path)], [ending], FakeAgent())
    assert code == 0
    assert "Até logo!" in out


def test_keyboard_interrupt_during_answer_exits_cleanly():
    agent = FakeAgent(error=KeyboardInterrupt())
    out, _ = run_with_inputs(agent, ["oi"])
    assert "Até logo!" in out


def test_new_session_starts_empty(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "dummy")
    agent = build_agent("nova", str(tmp_path))
    assert agent.messages == []
    assert (tmp_path / "session_nova").is_dir()


def test_requirements_declare_strands():
    requirements = Path(__file__).resolve().parent.parent / "requirements.txt"
    assert "strands-agents" in requirements.read_text()
