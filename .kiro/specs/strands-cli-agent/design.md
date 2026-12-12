# Design Document

## Overview

O Agent_CLI é um único módulo Python (`agent_cli.py`) que lê argumentos da linha de comando, cria um Strands_Agent com um File_Session_Manager e executa um loop interativo de leitura, envio e exibição. Toda a persistência fica a cargo do Strands: o Agent_CLI só escolhe o Session_ID e o Session_Directory e garante que o diretório é utilizável antes de criar o agente.

Decisões principais:

- **Sem streaming.** O agente é criado com `callback_handler=None` e o Agent_CLI imprime `str(result)` depois que a resposta termina. Isso evita a saída duplicada do `PrintingCallbackHandler` padrão e deixa o loop testável com um agente falso. O custo é que o usuário só vê a resposta quando ela está completa.
- **Agente injetável.** `run_loop` recebe qualquer chamável `str -> objeto`, o que permite testar o loop sem rede nem credenciais.
- **OpenAI como provedor.** O agente usa o `OpenAIModel` do Strands, com a chave em `OPENAI_API_KEY` e o modelo em `OPENAI_MODEL` (padrão `gpt-4o-mini`), para trocar de modelo sem mudar o código.
- **Sessões privadas.** O Session_Directory é criado com modo `700`, porque guarda o texto das conversas e o Strands avisa quando ele é legível por outros usuários.
- **Validação na CLI, não no SDK.** Session_ID e Session_Directory são verificados antes de o SDK ser usado, para que as mensagens de erro e os códigos de saída exigidos não dependam de detalhes internos do Strands.

## Architecture

```mermaid
flowchart TD
    A[python agent_cli.py --session X --session-dir D] --> B[parse_args]
    B -->|Session_ID com / ou \\| E1[argparse: erro, código 2]
    B --> C[prepare_session_dir]
    C -->|OSError ou sem permissão| E2[stderr: erro com caminho, código 1]
    C --> D[build_agent: FileSessionManager + Agent]
    D --> F[Boas-vindas + Session_ID]
    F --> G[run_loop]
    G --> H{User_Input}
    H -->|vazia| G
    H -->|sair / exit / quit| Z[Despedida, código 0]
    H -->|Ctrl+C / Ctrl+D| Z
    H -->|texto| I[agent texto]
    I -->|ok| J[Agente: resposta] --> G
    I -->|exceção| K[stderr: Erro: descrição] --> G
```

Arquivos do projeto (na raiz do repositório):

| Arquivo | Conteúdo |
|---|---|
| `agent_cli.py` | Todo o Agent_CLI |
| `requirements.txt` | `strands-agents[openai]` |
| `requirements-dev.txt` | `-r requirements.txt`, `pytest`, `hypothesis` |
| `tests/test_agent_cli.py` | Testes unitários, de propriedade e de integração |
| `README.md` | Pré-requisitos, instalação, execução, opções |

## Components and Interfaces

### Constantes

```python
EXIT_COMMANDS = {"sair", "exit", "quit"}
DEFAULT_SESSION_ID = "default"
DEFAULT_SESSION_DIR = "./sessions"
DEFAULT_MODEL = "gpt-4o-mini"
PROMPT = "Você: "
```

### `validate_session_id(value: str) -> str`

Usada como `type=` do argumento `--session` no argparse. Lança `argparse.ArgumentTypeError("Session_ID inválido: ...")` se `value` contém `/` ou `\`; caso contrário devolve `value` sem alterações. Os dois separadores são rejeitados em qualquer sistema operacional, para que o mesmo Session_ID funcione no macOS, Linux e Windows. Como o erro sai pelo argparse, o processo termina com o uso do comando, a mensagem e código de saída 2.

Requisitos: 3.1, 5.3.

### `parse_args(argv: list[str] | None) -> argparse.Namespace`

| Argumento | Tipo | Padrão |
|---|---|---|
| `--session` | `validate_session_id` | `DEFAULT_SESSION_ID` |
| `--session-dir` | `str` | `DEFAULT_SESSION_DIR` |

Requisitos: 3.1–3.4.

### `prepare_session_dir(path: str) -> None`

Executa `Path(path).mkdir(mode=0o700, parents=True, exist_ok=True)` e depois confere `os.access(path, os.W_OK | os.X_OK)`. Lança `OSError` em qualquer falha, inclusive quando o caminho existe mas não é gravável. O `FileSessionManager` também cria o diretório, mas a verificação explícita garante o erro antes de o SDK ser chamado, com o caminho na mensagem. O modo `700` só vale quando o diretório é criado; um diretório já existente mantém suas permissões.

Requisitos: 2.2, 5.2.

### `build_agent(session_id: str, session_dir: str) -> Agent`

```python
model = OpenAIModel(model_id=os.environ.get("OPENAI_MODEL", DEFAULT_MODEL))
session_manager = FileSessionManager(session_id=session_id, storage_dir=session_dir)
return Agent(model=model, session_manager=session_manager, callback_handler=None)
```

O `OpenAIModel` do Strands cria o cliente da OpenAI, que lê a chave de `OPENAI_API_KEY`. O modelo padrão é `gpt-4o-mini`. Ao ser criado com um `session_manager`, o `Agent` restaura sozinho as mensagens de uma sessão existente ou cria uma nova, e passa a gravar cada mensagem adicionada.

Requisitos: 2.1–2.5, 6.3.

### `run_loop(agent: Callable[[str], object]) -> None`

```text
try:
    repetir:
        texto = input(PROMPT).strip()
        se texto vazio: continuar
        se texto.lower() em EXIT_COMMANDS: sair do loop
        try:
            resultado = agent(texto)
        except Exception as exc:
            imprimir "Erro: {exc}" em stderr; continuar
        imprimir "Agente: {resultado}"
except (EOFError, KeyboardInterrupt):
    imprimir quebra de linha
imprimir "Até logo!"
```

O texto enviado ao agente é a User_Input sem espaços nas pontas. Os Exit_Commands são comparados sem diferenciar maiúsculas de minúsculas (`SAIR` também encerra). `except Exception` não captura `KeyboardInterrupt`, então Ctrl+C durante uma resposta também encerra o programa de forma limpa.

Requisitos: 1.2–1.4, 4.1–4.3, 5.1.

### `main(argv: list[str] | None = None) -> int`

1. `args = parse_args(argv)` (Session_ID inválido termina aqui com código 2).
2. `prepare_session_dir(args.session_dir)` e `build_agent(...)` dentro de `try/except OSError`. Na falha, imprime em stderr `Erro: não foi possível acessar ou criar o diretório de sessão '<caminho>': <detalhe>` e devolve 1.
3. Imprime a boas-vindas e o Session_ID:
   ```text
   Agente Strands. Digite 'sair', 'exit' ou 'quit' para encerrar.
   Sessão: <Session_ID>
   ```
4. `run_loop(agent)` e devolve 0.

O módulo termina com `if __name__ == "__main__": sys.exit(main())`.

Requisitos: 1.1, 3.5, 4.1, 4.3, 5.2, 6.1.

## Data Models

O Agent_CLI não define modelos de dados próprios. O estado persistido é o do `FileSessionManager`, cuja estrutura é definida pelo SDK; o Agent_CLI nunca lê nem escreve esses arquivos diretamente:

```text
<Session_Directory>/
  session_<Session_ID>/
    session.json
    agents/
      agent_<agent_id>/
        agent.json
        messages/
          message_<n>.json
```

O `agent_id` é o padrão do `Agent` (`default`), já que há um único agente por sessão.

## Correctness Properties

Uma propriedade é uma afirmação que deve valer em todas as execuções válidas do sistema. Cada propriedade abaixo é verificada por um teste baseado em propriedades (Hypothesis) e indica os critérios de aceitação que cobre.

### Property 1: Entrada válida é encaminhada e respondida

*Para qualquer* User_Input que não seja vazia nem um Exit_Command, `run_loop` chama o agente exatamente uma vez com `entrada.strip()`, imprime `Agente: <str(resultado)>` e volta a pedir a próxima entrada.

**Validates: Requirements 1.3, 1.4**

### Property 2: Entrada em branco é ignorada

*Para qualquer* string formada só por espaços em branco (inclusive a vazia), `run_loop` não chama o agente e pede a próxima entrada.

**Validates: Requirements 4.2**

### Property 3: Exit_Command encerra o loop

*Para qualquer* Exit_Command, com qualquer combinação de maiúsculas e minúsculas e espaços nas pontas, `run_loop` termina sem chamar o agente.

**Validates: Requirements 4.1**

### Property 4: Exceção do agente não encerra o loop

*Para qualquer* exceção (subclasse de `Exception`) lançada pelo agente, `run_loop` imprime em stderr uma mensagem que contém `str(exceção)` e continua lendo entradas.

**Validates: Requirements 5.1**

### Property 5: Validação de Session_ID

*Para qualquer* string que contenha `/` ou `\`, `validate_session_id` lança `ArgumentTypeError`. *Para qualquer* string sem esses caracteres, ela devolve a própria string.

**Validates: Requirements 3.1, 5.3**

### Property 6: Persistência de ida e volta

*Para qualquer* sequência de User_Inputs enviada a um agente criado com `build_agent(id, dir)`, um segundo agente criado com o mesmo `id` e `dir` começa com as mesmas mensagens (`agent.messages`) que o primeiro tinha ao final.

**Validates: Requirements 2.3, 2.5**

## Error Handling

| Situação | Detecção | Saída | Código |
|---|---|---|---|
| Session_ID com `/` ou `\` | `validate_session_id` via argparse | Uso + `Session_ID inválido: ...` em stderr | 2 |
| Session_Directory não pode ser criado ou não é gravável | `OSError` em `prepare_session_dir` ou `build_agent` | `Erro: não foi possível acessar ou criar o diretório de sessão '<caminho>': ...` em stderr | 1 |
| Exceção ao processar uma User_Input (chave inválida, rede, limite de uso, modelo inexistente) | `except Exception` em `run_loop` | `Erro: <descrição>` em stderr, volta ao prompt | — |
| Ctrl+C ou Ctrl+D | `KeyboardInterrupt` / `EOFError` em `run_loop` | Quebra de linha + `Até logo!` | 0 |

Limitação conhecida: se o Ctrl+C chegar enquanto o agente responde, a mensagem do usuário pode já ter sido gravada sem a resposta. Ao retomar a sessão, o histórico terá essa mensagem sem resposta; o tratamento desse caso fica a cargo do Strands e não é coberto por estes requisitos.

## Testing Strategy

Ferramentas: `pytest` e `hypothesis`, declarados só em `requirements-dev.txt`. Nenhum teste automático chama a API da OpenAI.

**Testes de propriedade** (Properties 1–5): usam um agente falso (função que registra as chamadas e devolve uma resposta fixa ou lança uma exceção). A entrada é simulada com `unittest.mock.patch("builtins.input", side_effect=[...])`, terminando sempre com `EOFError` ou um Exit_Command, e a saída é capturada com `contextlib.redirect_stdout` / `redirect_stderr`. Essas ferramentas são usadas no lugar de `capsys` porque o Hypothesis não aceita fixtures com escopo de função dentro de `@given`.

**Teste de integração** (Property 6): usa `build_agent` real com um diretório de `tmp_path` e um modelo falso, uma subclasse de `strands.models.Model` que devolve texto fixo sem acessar a rede. O modelo falso é injetado substituindo o modelo do agente após `build_agent`. Como cada exemplo grava em disco, o teste roda com `max_examples` baixo (por exemplo, 20).

**Testes de exemplo**:

- `parse_args([])` devolve `default` e `./sessions` (3.2, 3.4); `--session` e `--session-dir` são respeitados (3.1, 3.3).
- `main` com Session_ID inválido termina com código diferente de 0 (5.3).
- `main` com Session_Directory apontando para um arquivo existente, ou para um diretório sem permissão de escrita, imprime o caminho e devolve 1 (5.2).
- A saída inicial de `main` contém a instrução de encerramento e o Session_ID (1.1, 3.5).
- `main`, com `build_agent` substituído pelo agente falso, devolve 0 ao receber `sair`, `EOFError` ou `KeyboardInterrupt`, e imprime `Até logo!` nos dois últimos casos (4.1, 4.3).
- Uma sessão nova cria `session_<id>` no diretório e começa sem mensagens (2.4).

**Verificação manual** (com uma `OPENAI_API_KEY` real): conversar, sair, reabrir com o mesmo `--session` e conferir que o agente lembra do assunto; repetir com outro `--session` e conferir que não lembra.

### Rastreabilidade

| Requisito | Componente | Teste |
|---|---|---|
| 1.1 | `main` | Exemplo: saída inicial |
| 1.2 | `run_loop` | Properties 1–4 (o loop pede entrada a cada volta) |
| 1.3, 1.4 | `run_loop` | Property 1 |
| 2.1, 2.2 | `build_agent`, `prepare_session_dir` | Property 6 |
| 2.3, 2.5 | `build_agent` (Strands) | Property 6 |
| 2.4 | `build_agent` (Strands) | Exemplo: sessão nova |
| 3.1–3.4 | `parse_args`, `validate_session_id` | Property 5 e exemplos de `parse_args` |
| 3.5 | `main` | Exemplo: saída inicial |
| 4.1 | `run_loop`, `main` | Property 3 e exemplo de código de saída |
| 4.2 | `run_loop` | Property 2 |
| 4.3 | `run_loop`, `main` | Exemplo com `EOFError` e `KeyboardInterrupt` |
| 5.1 | `run_loop` | Property 4 |
| 5.2 | `prepare_session_dir`, `main` | Exemplo: diretório inválido |
| 5.3 | `validate_session_id` | Property 5 e exemplo de `main` |
| 6.1–6.4 | Estrutura do projeto | Revisão dos arquivos |
