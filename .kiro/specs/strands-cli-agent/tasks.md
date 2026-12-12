# Implementation Plan: strands-cli-agent

## Overview

Implementação do Agent_CLI em um único módulo Python (`agent_cli.py`), com o Strands Agents SDK, o provedor OpenAI e o `FileSessionManager`. Cada tarefa indica os requisitos que cobre; as tarefas de teste indicam a propriedade do design que verificam.

## Tasks

- [x] 1. Criar a estrutura do projeto
  - Criar `requirements.txt` com `strands-agents[openai]`
  - Criar `requirements-dev.txt` com `-r requirements.txt`, `pytest` e `hypothesis`
  - Criar `agent_cli.py` com as constantes `EXIT_COMMANDS`, `DEFAULT_SESSION_ID`, `DEFAULT_SESSION_DIR`, `DEFAULT_MODEL` e `PROMPT`
  - _Requirements: 6.1, 6.2_

- [x] 2. Implementar os argumentos de linha de comando
  - [x] 2.1 Implementar `validate_session_id` e `parse_args`
    - `--session` usa `validate_session_id` como `type=` e tem padrão `default`
    - `--session-dir` tem padrão `./sessions`
    - Session_ID com `/` ou `\` gera `ArgumentTypeError` (argparse termina com código 2)
    - _Requirements: 3.1, 3.2, 3.3, 3.4, 5.3_
  - [x]* 2.2 Escrever teste de propriedade para a validação de Session_ID
    - **Property 5: Validação de Session_ID**
    - **Validates: Requirements 3.1, 5.3**
  - [x]* 2.3 Escrever testes de exemplo para `parse_args` e Session_ID inválido em `main`
    - _Requirements: 3.1, 3.2, 3.3, 3.4, 5.3_

- [x] 3. Implementar o diretório de sessão e a criação do agente
  - [x] 3.1 Implementar `prepare_session_dir`
    - Criar o diretório com `mkdir(mode=0o700, parents=True, exist_ok=True)`
    - Lançar `PermissionError` se `os.access(path, os.W_OK | os.X_OK)` falhar
    - _Requirements: 2.2, 5.2_
  - [x] 3.2 Implementar `build_agent`
    - `OpenAIModel` com `model_id` de `OPENAI_MODEL` (padrão `gpt-4o-mini`)
    - `FileSessionManager(session_id=..., storage_dir=...)`
    - `Agent(model=..., session_manager=..., callback_handler=None)`
    - _Requirements: 2.1, 2.2, 2.3, 2.4, 2.5, 6.3_
  - [x]* 3.3 Escrever teste de integração de persistência com um modelo falso
    - **Property 6: Persistência de ida e volta**
    - **Validates: Requirements 2.3, 2.5**
  - [x]* 3.4 Escrever teste de exemplo para sessão nova
    - _Requirements: 2.4_

- [x] 4. Implementar o loop interativo
  - [x] 4.1 Implementar `run_loop`
    - Ler com `input(PROMPT)`, aplicar `strip()` e ignorar entradas vazias
    - Encerrar com Exit_Command, sem diferenciar maiúsculas de minúsculas
    - Enviar o texto ao agente e imprimir `Agente: <resposta>`
    - Capturar `Exception` do agente, imprimir `Erro: <descrição>` em stderr e continuar
    - Capturar `EOFError` e `KeyboardInterrupt` e imprimir `Até logo!`
    - _Requirements: 1.2, 1.3, 1.4, 4.1, 4.2, 4.3, 5.1_
  - [x]* 4.2 Escrever teste de propriedade para entrada válida
    - **Property 1: Entrada válida é encaminhada e respondida**
    - **Validates: Requirements 1.3, 1.4**
  - [x]* 4.3 Escrever teste de propriedade para entrada em branco
    - **Property 2: Entrada em branco é ignorada**
    - **Validates: Requirements 4.2**
  - [x]* 4.4 Escrever teste de propriedade para Exit_Command
    - **Property 3: Exit_Command encerra o loop**
    - **Validates: Requirements 4.1**
  - [x]* 4.5 Escrever teste de propriedade para exceções do agente
    - **Property 4: Exceção do agente não encerra o loop**
    - **Validates: Requirements 5.1**

- [x] 5. Implementar `main`
  - [x] 5.1 Ligar argumentos, diretório, agente, boas-vindas e loop
    - Capturar `OSError` de `prepare_session_dir` e `build_agent`, imprimir o caminho em stderr e devolver 1
    - Imprimir a instrução de encerramento e o Session_ID
    - Devolver 0 ao fim do loop; `sys.exit(main())` no `__main__`
    - _Requirements: 1.1, 3.5, 4.1, 4.3, 5.2, 6.1_
  - [x]* 5.2 Escrever testes de exemplo para `main`
    - Saída inicial, códigos de saída com `sair`, Ctrl+C e Ctrl+D, diretório que é arquivo e diretório sem permissão
    - _Requirements: 1.1, 3.5, 4.1, 4.3, 5.2_

- [x] 6. Escrever o README
  - Pré-requisitos, instalação, `OPENAI_API_KEY`, execução, opções e como sair
  - _Requirements: 6.4_

- [x] 7. Checkpoint: todos os testes automáticos passam
  - `python -m pytest tests` (19 testes)

- [ ] 8. Verificação manual com uma `OPENAI_API_KEY` real
  - Conversar, sair e reabrir com o mesmo `--session`: o agente lembra do assunto
  - Reabrir com outro `--session`: o agente não lembra
  - _Requirements: 2.3, 2.4, 2.5, 3.1_

## Notes

- Tarefas marcadas com `*` são testes; os testes de propriedade usam Hypothesis e indicam a propriedade do design que verificam.
- Nenhum teste automático chama a API da OpenAI: o loop é testado com um agente falso e a persistência com uma subclasse falsa de `strands.models.Model`.
