import io
import json
import sys
import unicodedata
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import pytest
from strands.models import Model
from hypothesis import given, settings
from hypothesis import strategies as st
from strands.agent.state import AgentState
from strands.tools.executors import SequentialToolExecutor

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import bank_agent
from bank_agent import (
    BALANCE_LIMIT,
    CREDENTIALS_FILE,
    Confirmation,
    DEPOSIT,
    TIMEZONE,
    TRANSACTION_LIMIT,
    WITHDRAWAL,
    balance,
    build_agent,
    build_system_prompt,
    check_credentials,
    contains_password,
    create_credentials,
    credentials_path,
    deposit,
    load_credentials,
    save_credentials,
    validate_new_credentials,
    format_brl,
    main,
    parse_amount,
    statement,
    validate_account,
    withdraw,
)

START = datetime(2026, 12, 12, 10, 0, tzinfo=TIMEZONE)

cents = st.integers(min_value=1, max_value=TRANSACTION_LIMIT + 200_000)
operations = st.lists(
    st.tuples(st.sampled_from([DEPOSIT, WITHDRAWAL]), cents, st.integers(min_value=0, max_value=90)),
    max_size=40,
)


LOGIN, PASSWORD = "cliente", "senha-forte-1"
CREDS = create_credentials(LOGIN, PASSWORD)


def approve(description):
    return None


def apply(state, kind, amount_cents, now, confirm=approve):
    with redirect_stdout(io.StringIO()):
        operation = deposit if kind == DEPOSIT else withdraw
        return operation(state, amount_cents / 100, now, confirm)


def run_operations(ops):
    state = AgentState()
    now = START
    for kind, amount, gap in ops:
        now += timedelta(seconds=gap)
        yield state, kind, amount, now, apply(state, kind, amount, now)


def snapshot(state):
    return json.dumps(state.get(), sort_keys=True)


# Feature: strands-bank-agent, Property 1: Invariante da conta
@given(operations)
def test_account_invariant(ops):
    for state, *_ in run_operations(ops):
        balance_cents = state.get("saldo_centavos") or 0
        transactions = state.get("transacoes") or []
        total = sum(t["valor_centavos"] if t["tipo"] == DEPOSIT else -t["valor_centavos"] for t in transactions)
        assert balance_cents == total
        assert 0 <= balance_cents <= BALANCE_LIMIT
        validate_account(state)


# Feature: strands-bank-agent, Property 2: Operação aceita altera exatamente o valor
# Feature: strands-bank-agent, Property 3: Recusa não altera o estado
@given(operations, st.sampled_from([DEPOSIT, WITHDRAWAL]), cents)
def test_accepted_changes_exactly_and_refused_changes_nothing(ops, kind, amount):
    state, now = AgentState(), START
    for state, _, _, now, _ in run_operations(ops):
        pass
    before = snapshot(state)
    before_balance = state.get("saldo_centavos") or 0
    before_count = len(state.get("transacoes") or [])
    now += timedelta(seconds=1)
    result = apply(state, kind, amount, now)
    if result.startswith("Operação recusada"):
        assert snapshot(state) == before
    else:
        sign = 1 if kind == DEPOSIT else -1
        assert state.get("saldo_centavos") == before_balance + sign * amount
        transactions = state.get("transacoes")
        assert len(transactions) == before_count + 1
        assert transactions[-1] == {
            "tipo": kind,
            "valor_centavos": amount,
            "saldo_centavos": before_balance + sign * amount,
            "data_hora": now.isoformat(),
        }


@given(st.sampled_from([DEPOSIT, WITHDRAWAL]), st.integers(min_value=TRANSACTION_LIMIT + 1, max_value=10**9))
def test_amount_over_transaction_limit_is_refused(kind, amount):
    state = AgentState({"saldo_centavos": BALANCE_LIMIT - 1, "transacoes": []})
    assert apply(state, kind, amount, START).startswith("Operação recusada")


def test_withdraw_more_than_balance_is_refused():
    state = AgentState()
    apply(state, DEPOSIT, 5_000, START)
    assert "saldo insuficiente" in apply(state, WITHDRAWAL, 5_001, START)
    assert state.get("saldo_centavos") == 5_000


def test_deposit_over_balance_limit_is_refused():
    state = AgentState({"saldo_centavos": BALANCE_LIMIT - 50, "transacoes": []})
    assert "saldo máximo" in apply(state, DEPOSIT, 51, START)


# Feature: strands-bank-agent, Property 4: Limite de depósitos por minuto
@given(operations)
def test_deposit_rate_limit(ops):
    state = AgentState()
    for state, *_ in run_operations(ops):
        pass
    moments = [datetime.fromisoformat(t["data_hora"]) for t in state.get("transacoes") or [] if t["tipo"] == DEPOSIT]
    for start in moments:
        assert sum(1 for m in moments if start <= m < start + timedelta(seconds=60)) <= 5


def test_sixth_deposit_in_a_minute_is_refused_and_allowed_later():
    state = AgentState()
    for i in range(5):
        assert "aceito" in apply(state, DEPOSIT, 100, START + timedelta(seconds=i))
    assert "5 depósitos por minuto" in apply(state, DEPOSIT, 100, START + timedelta(seconds=59))
    assert "aceito" in apply(state, DEPOSIT, 100, START + timedelta(seconds=60))


# Feature: strands-bank-agent, Property 5: Validação de valor
@given(st.integers(min_value=1, max_value=10**12))
def test_parse_amount_round_trip(amount):
    assert parse_amount(amount / 100) == amount


@given(st.integers(min_value=1, max_value=10**9), st.integers(min_value=1, max_value=9))
def test_parse_amount_rejects_three_decimals(base, extra):
    with pytest.raises(ValueError):
        parse_amount((base * 10 + extra) / 1000)


@pytest.mark.parametrize("value", [0, -1, -0.01, float("nan"), float("inf"), "10", True, None])
def test_parse_amount_rejects_invalid(value):
    with pytest.raises(ValueError):
        parse_amount(value)


# Feature: strands-bank-agent, Property 6: Formatação em reais
@given(st.integers(min_value=0, max_value=BALANCE_LIMIT))
def test_format_brl(amount):
    text = format_brl(amount)
    assert text.startswith("R$ ")
    assert round(float(text[3:].replace(".", "").replace(",", ".")) * 100) == amount


def test_format_brl_example():
    assert format_brl(123456) == "R$ 1.234,56"
    assert format_brl(0) == "R$ 0,00"
    assert format_brl(BALANCE_LIMIT) == "R$ 999.999,99"


# Feature: strands-bank-agent, Property 7: Extrato completo e em ordem
@given(operations)
def test_statement_lists_all_in_order(ops):
    state = AgentState()
    for state, *_ in run_operations(ops):
        pass
    lines = statement(state).splitlines()
    transactions = state.get("transacoes") or []
    if not transactions:
        assert lines[0] == "Nenhuma transação."
    else:
        assert len(lines) == len(transactions) + 1
        for line, t in zip(lines, transactions):
            assert format_brl(t["valor_centavos"]) in line
            assert f"Saldo {format_brl(t['saldo_centavos'])}" in line
    assert lines[-1] == balance(state)


def valid_state():
    state = AgentState()
    apply(state, DEPOSIT, 10_000, START)
    apply(state, WITHDRAWAL, 2_500, START + timedelta(seconds=5))
    return state.get()


corruptions = [
    lambda s: s.update(saldo_centavos=s["saldo_centavos"] + 1),
    lambda s: s.update(saldo_centavos=-1),
    lambda s: s.update(saldo_centavos=BALANCE_LIMIT + 1),
    lambda s: s.update(saldo_centavos="7500"),
    lambda s: s["transacoes"][0].update(tipo="transferencia"),
    lambda s: s["transacoes"][0].update(valor_centavos=-10_000),
    lambda s: s["transacoes"][0].update(valor_centavos=TRANSACTION_LIMIT + 1),
    lambda s: s["transacoes"][1].update(saldo_centavos=0),
    lambda s: s["transacoes"][1].update(data_hora="ontem"),
    lambda s: s["transacoes"][1].update(data_hora="2026-12-12T10:00:00"),
    lambda s: s.update(transacoes="nada"),
]


# Feature: strands-bank-agent, Property 8: Estado inconsistente é rejeitado
@pytest.mark.parametrize("corrupt", corruptions)
def test_inconsistent_state_is_rejected(corrupt):
    data = valid_state()
    validate_account(AgentState(data))
    corrupt(data)
    with pytest.raises(ValueError):
        validate_account(AgentState(data))


def test_empty_state_is_valid():
    validate_account(AgentState())


# Feature: strands-bank-agent, Property 9: System_Prompt com data e hora
@given(st.datetimes(timezones=st.just(TIMEZONE)))
def test_system_prompt_has_datetime(now):
    prompt = build_system_prompt(now)
    assert f"{now:%d/%m/%Y %H:%M}" in prompt
    assert "Nunca calcule, estime, arredonde ou invente valores" in prompt
    assert "Você é Nexo" in prompt


class Recorder:
    system_prompt = ""

    def __init__(self):
        self.calls = []

    def __call__(self, text, invocation_state=None):
        self.calls.append((text, invocation_state))
        return self.system_prompt


def test_ask_refreshes_system_prompt_and_passes_confirmation():
    recorder, confirm = Recorder(), object()
    fixed = datetime(2027, 1, 2, 3, 4, tzinfo=TIMEZONE)
    with patch.object(bank_agent, "datetime") as fake:
        fake.now.return_value = fixed
        assert "02/01/2027 03:04" in bank_agent.ask(recorder, "oi", CREDS, confirm)
    assert recorder.calls == [("oi", {"confirmar": confirm})]


@pytest.mark.parametrize("text", [PASSWORD, f"minha senha é {PASSWORD}.", f'"{PASSWORD}"'])
def test_ask_blocks_message_with_password(text):
    recorder = Recorder()
    with pytest.raises(ValueError, match="senha"):
        bank_agent.ask(recorder, text, CREDS, approve)
    assert recorder.calls == []


def test_system_prompt_forbids_asking_password():
    assert "Nunca peça, aceite, repita ou comente nome ou senha" in build_system_prompt(START)


class ToolCallingModel(Model):
    def __init__(self):
        self.next_call = None

    def update_config(self, **model_config):
        pass

    def get_config(self):
        return {}

    async def structured_output(self, output_model, prompt, system_prompt=None, **kwargs):
        raise NotImplementedError
        yield

    async def stream(self, messages, tool_specs=None, system_prompt=None, **kwargs):
        yield {"messageStart": {"role": "assistant"}}
        if any("text" in block for block in messages[-1]["content"]):
            name, args = self.next_call
            yield {"contentBlockStart": {"start": {"toolUse": {"toolUseId": f"t{len(messages)}", "name": name}}}}
            yield {"contentBlockDelta": {"delta": {"toolUse": {"input": json.dumps(args)}}}}
            yield {"contentBlockStop": {}}
            yield {"messageStop": {"stopReason": "tool_use"}}
        else:
            yield {"contentBlockStart": {"start": {}}}
            yield {"contentBlockDelta": {"delta": {"text": "pronto"}}}
            yield {"contentBlockStop": {}}
            yield {"messageStop": {"stopReason": "end_turn"}}


def new_agent(session_id, session_dir):
    agent = build_agent(session_id, str(session_dir))
    agent.model = ToolCallingModel()
    return agent


def call_tool(agent, name, confirm=approve, **args):
    agent.model.next_call = (name, args)
    out = io.StringIO()
    with redirect_stdout(out):
        bank_agent.ask(agent, "pedido", CREDS, confirm)
    return out.getvalue()


# Feature: strands-bank-agent, Property 10: Persistência e isolamento
@settings(max_examples=10, deadline=None)
@given(st.lists(st.tuples(st.sampled_from(["depositar", "sacar"]), st.integers(1, 200_000)), max_size=5))
def test_session_round_trip_and_isolation(tmp_path_factory, ops):
    session_dir = tmp_path_factory.mktemp("sessoes")
    agent = new_agent("conta", session_dir)
    for name, amount in ops:
        call_tool(agent, name, valor=amount / 100)
    restored = new_agent("conta", session_dir)
    assert restored.state.get() == agent.state.get()
    other = new_agent("outra", session_dir)
    assert (other.state.get("saldo_centavos") or 0) == 0
    assert not other.state.get("transacoes")


@pytest.fixture(autouse=True)
def openai_key(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "dummy")


def test_agent_configuration(tmp_path):
    agent = build_agent("conta", str(tmp_path))
    assert sorted(agent.tool_names) == ["depositar", "extrato", "sacar", "saldo"]
    assert isinstance(agent.tool_executor, SequentialToolExecutor)
    assert agent.model.config["params"] == {"reasoning": {"effort": "high"}}
    assert agent.model.config["model_id"] == "gpt-6.2-astra"


def test_tool_prints_receipt(tmp_path):
    agent = new_agent("conta", tmp_path)
    out = call_tool(agent, "depositar", valor=150.75) + call_tool(agent, "saldo")
    assert "[banco] Depósito de R$ 150,75 aceito. Saldo: R$ 150,75." in out
    assert "[banco] Saldo: R$ 150,75." in out


def test_tools_fail_closed_without_confirmation(tmp_path):
    agent = new_agent("conta", tmp_path)
    with redirect_stdout(io.StringIO()) as out:
        agent.tool.depositar(valor=10)
    assert "confirmação de identidade indisponível" in out.getvalue()
    assert agent.state.get("saldo_centavos") is None


def test_tool_asks_identity_in_terminal(tmp_path):
    agent = new_agent("conta", tmp_path)
    confirm = Confirmation(CREDS, lambda _: LOGIN, lambda _: PASSWORD)
    out = call_tool(agent, "depositar", confirm, valor=20)
    assert "[banco] Confirme o depósito de R$ 20,00 com seu nome e senha." in out
    assert agent.state.get("saldo_centavos") == 2_000
    wrong = Confirmation(CREDS, lambda _: LOGIN, lambda _: "errada-123")
    out = call_tool(agent, "sacar", wrong, valor=5)
    assert "confirmação de identidade falhou" in out
    assert agent.state.get("saldo_centavos") == 2_000


def test_password_never_reaches_session_files(tmp_path):
    agent = new_agent("conta", tmp_path)
    confirm = Confirmation(CREDS, lambda _: LOGIN, lambda _: PASSWORD)
    call_tool(agent, "depositar", confirm, valor=20)
    call_tool(agent, "sacar", confirm, valor=5)
    for file in tmp_path.rglob("*"):
        if file.is_file():
            assert PASSWORD not in file.read_text()


valid_names = st.text(st.characters(categories=["Lu", "Ll"]), min_size=2, max_size=32).filter(
    lambda s: s.isalpha() and s == unicodedata.normalize("NFC", s)
)
valid_passwords = st.text(st.characters(codec="utf-8", exclude_categories=["Cs"]), min_size=8, max_size=40)


# Feature: strands-bank-agent, Property 11: Credenciais
@settings(max_examples=15, deadline=None)
@given(valid_names, valid_passwords, valid_passwords, valid_names)
def test_credentials_round_trip(name, password, other_password, other_name):
    creds = create_credentials(name, password)
    assert check_credentials(creds, name, password)
    assert password not in json.dumps({k: v for k, v in creds.items() if k != "nome"}, ensure_ascii=False)
    if other_password != password:
        assert not check_credentials(creds, name, other_password)
    if other_name != name:
        assert not check_credentials(creds, other_name, password)


@pytest.mark.parametrize(
    "name, password",
    [("a", "senha-forte-1"), ("com espaço", "senha-forte-1"), ("joao1", "senha-forte-1"),
     ("ana.maria", "senha-forte-1"), ("a" * 33, "senha-forte-1"), ("", "senha-forte-1"),
     ("cliente", "curta"), ("cliente", "x" * 129), ("Clientes", "clientes")],
)
def test_invalid_new_credentials(name, password):
    with pytest.raises(ValueError):
        validate_new_credentials(name, password)


def test_credentials_file_is_private_and_never_overwritten(tmp_path):
    path = tmp_path / "session_x" / CREDENTIALS_FILE
    save_credentials(path, CREDS)
    assert path.stat().st_mode & 0o777 == 0o600
    assert load_credentials(path) == CREDS
    with pytest.raises(FileExistsError):
        save_credentials(path, create_credentials("outro", "outra-senha-1"))


@pytest.mark.parametrize("content", ["{", "[]", json.dumps({"login": "x"}), json.dumps({**CREDS, "n": 2})])
def test_malformed_credentials_file(tmp_path, content):
    path = tmp_path / CREDENTIALS_FILE
    path.write_text(content)
    with pytest.raises(ValueError):
        load_credentials(path)


# Feature: strands-bank-agent, Property 12: Operação só com identidade confirmada
@given(operations, st.sampled_from([DEPOSIT, WITHDRAWAL]), cents)
def test_operation_needs_confirmation(ops, kind, amount):
    state, now = AgentState(), START
    for state, _, _, now, _ in run_operations(ops):
        pass
    before = snapshot(state)
    asked = []
    result = apply(state, kind, amount, now + timedelta(seconds=1), lambda d: asked.append(d) or "negado")
    assert snapshot(state) == before
    assert result.startswith("Operação recusada")
    accepted = apply(state, kind, amount, now + timedelta(seconds=1))
    if "aceito" in accepted:
        assert len(asked) == 1 and format_brl(amount) in asked[0]
    else:
        assert asked == []


def test_confirmation_locks_after_three_failures():
    answers = iter(["errada-1", "errada-2", "errada-3", PASSWORD])
    confirm = Confirmation(CREDS, lambda _: LOGIN, lambda _: next(answers))
    with redirect_stdout(io.StringIO()):
        results = [confirm("saque de R$ 1,00") for _ in range(4)]
    assert results[:3] == ["confirmação de identidade falhou"] * 3
    assert "bloqueados" in results[3]
    assert next(answers) == PASSWORD


def test_name_accepts_accents_and_is_normalized():
    validate_new_credentials("João", "senha-forte-1")
    creds = create_credentials("João", "senha-forte-1")
    assert check_credentials(creds, unicodedata.normalize("NFD", " João "), "senha-forte-1")
    assert not check_credentials(creds, "joão", "senha-forte-1")


def test_system_prompt_has_owasp_protocols():
    prompt = build_system_prompt(START)
    assert "OWASP Top 10 for Agentic Applications 2026" in prompt
    for code in [f"ASI{n:02d}" for n in range(1, 11)]:
        assert code in prompt


def test_contains_password():
    assert contains_password(CREDS, f"a senha: {PASSWORD}!")
    assert not contains_password(CREDS, "quero depositar 100 reais")


def run_main(argv, inputs, secrets_=()):
    out, err = io.StringIO(), io.StringIO()
    with (
        patch("builtins.input", side_effect=inputs),
        patch("getpass.getpass", side_effect=list(secrets_)),
        redirect_stdout(out),
        redirect_stderr(err),
    ):
        code = main(argv)
    return code, out.getvalue(), err.getvalue()


def test_main_enrolls_then_requires_login(tmp_path):
    argv = ["--session", "cliente", "--session-dir", str(tmp_path)]
    code, out, _ = run_main(argv, [LOGIN, "sair"], [PASSWORD, PASSWORD])
    assert code == 0
    assert "Primeiro acesso" in out
    assert "Sessão: cliente" in out and "'sair'" in out and "Até logo!" in out
    assert f"Olá, {LOGIN}!" in out
    assert "Nexo, seu assistente bancário." in out
    creds = load_credentials(credentials_path(str(tmp_path), "cliente"))
    assert check_credentials(creds, LOGIN, PASSWORD)
    code, out, _ = run_main(argv, [LOGIN, "sair"], [PASSWORD])
    assert code == 0
    assert "Primeiro acesso" not in out


def test_main_enroll_retries_mismatch_and_weak_password(tmp_path):
    argv = ["--session", "cliente", "--session-dir", str(tmp_path)]
    code, out, _ = run_main(argv, [LOGIN, LOGIN, LOGIN, "sair"], [PASSWORD, "outra-senha", "curta", "curta", PASSWORD, PASSWORD])
    assert code == 0
    assert "não conferem" in out
    assert "Credenciais inválidas" in out


def test_main_denies_after_three_wrong_logins(tmp_path):
    save_credentials(credentials_path(str(tmp_path), "cliente"), CREDS)
    with patch.object(bank_agent, "build_agent") as fake_build:
        fake_build.return_value.state = AgentState()
        code, _, err = run_main(
            ["--session", "cliente", "--session-dir", str(tmp_path)], [LOGIN, LOGIN, "outro"], ["x", "y", PASSWORD]
        )
    assert code == 1
    assert "Acesso negado" in err
    fake_build.return_value.assert_not_called()


def test_main_rejects_account_without_credentials(tmp_path):
    agent = new_agent("conta", tmp_path)
    call_tool(agent, "depositar", valor=10)
    code, _, err = run_main(["--session", "conta", "--session-dir", str(tmp_path)], [], [])
    assert code == 1
    assert "credenciais" in err
    assert not credentials_path(str(tmp_path), "conta").exists()


def test_main_replies_as_nexo(tmp_path):
    save_credentials(credentials_path(str(tmp_path), "cliente"), CREDS)
    with patch.object(bank_agent, "build_agent") as fake_build:
        fake_build.return_value.state = AgentState()
        fake_build.return_value.return_value = "Olá, sou o Nexo."
        code, out, _ = run_main(
            ["--session", "cliente", "--session-dir", str(tmp_path)], [LOGIN, "oi", "sair"], [PASSWORD]
        )
    assert code == 0
    assert "Nexo: Olá, sou o Nexo." in out


def test_main_ctrl_d_during_login_exits_cleanly(tmp_path):
    code, out, _ = run_main(["--session-dir", str(tmp_path)], EOFError())
    assert code == 0
    assert "Até logo!" in out


def test_main_rejects_inconsistent_session(tmp_path):
    agent = new_agent("conta", tmp_path)
    call_tool(agent, "depositar", valor=10)
    agent_file = tmp_path / "session_conta" / "agents" / "agent_banco" / "agent.json"
    data = json.loads(agent_file.read_text())
    data["state"]["saldo_centavos"] = 1_000_000
    agent_file.write_text(json.dumps(data))
    tampered = agent_file.read_text()
    code, _, err = run_main(["--session", "conta", "--session-dir", str(tmp_path)], ["sair"])
    assert code == 1
    assert "inconsistentes" in err
    assert agent_file.read_text() == tampered


def test_main_rejects_invalid_session_id(tmp_path):
    with pytest.raises(SystemExit) as exc, redirect_stderr(io.StringIO()):
        main(["--session", "../x", "--session-dir", str(tmp_path)])
    assert exc.value.code != 0


def test_requirements_are_pinned():
    for name in ["requirements.txt", "requirements-dev.txt"]:
        for line in (ROOT / name).read_text().splitlines():
            if line and not line.startswith("-r"):
                assert "==" in line


def test_no_dynamic_code_execution():
    source = (ROOT / "bank_agent.py").read_text()
    assert "eval(" not in source
    assert "exec(" not in source
    assert "subprocess" not in source
