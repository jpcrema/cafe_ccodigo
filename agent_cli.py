import argparse
import os
import sys
from pathlib import Path

from strands import Agent
from strands.models.openai import OpenAIModel
from strands.session.file_session_manager import FileSessionManager

EXIT_COMMANDS = {"sair", "exit", "quit"}
DEFAULT_SESSION_ID = "default"
DEFAULT_SESSION_DIR = "./sessions"
DEFAULT_MODEL = "gpt-4o-mini"
PROMPT = "Você: "


def validate_session_id(value: str) -> str:
    if "/" in value or "\\" in value:
        raise argparse.ArgumentTypeError(f"Session_ID inválido: '{value}' contém separador de caminho")
    return value


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Agente de IA interativo com Strands e OpenAI.")
    parser.add_argument("--session", type=validate_session_id, default=DEFAULT_SESSION_ID)
    parser.add_argument("--session-dir", default=DEFAULT_SESSION_DIR)
    return parser.parse_args(argv)


def prepare_session_dir(path: str) -> None:
    Path(path).mkdir(mode=0o700, parents=True, exist_ok=True)
    if not os.access(path, os.W_OK | os.X_OK):
        raise PermissionError(f"sem permissão de escrita em '{path}'")


def build_agent(session_id: str, session_dir: str) -> Agent:
    model = OpenAIModel(model_id=os.environ.get("OPENAI_MODEL", DEFAULT_MODEL))
    session_manager = FileSessionManager(session_id=session_id, storage_dir=session_dir)
    return Agent(model=model, session_manager=session_manager, callback_handler=None)


def run_loop(agent, label: str = "Agente") -> None:
    try:
        while True:
            text = input(PROMPT).strip()
            if not text:
                continue
            if text.lower() in EXIT_COMMANDS:
                break
            try:
                result = agent(text)
            except Exception as exc:
                print(f"Erro: {exc}", file=sys.stderr)
                continue
            print(f"{label}: {result}")
    except (EOFError, KeyboardInterrupt):
        print()
    print("Até logo!")


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        prepare_session_dir(args.session_dir)
        agent = build_agent(args.session, args.session_dir)
    except OSError as exc:
        print(
            f"Erro: não foi possível acessar ou criar o diretório de sessão '{args.session_dir}': {exc}",
            file=sys.stderr,
        )
        return 1
    print("Agente Strands. Digite 'sair', 'exit' ou 'quit' para encerrar.")
    print(f"Sessão: {args.session}")
    run_loop(agent)
    return 0


if __name__ == "__main__":
    sys.exit(main())
