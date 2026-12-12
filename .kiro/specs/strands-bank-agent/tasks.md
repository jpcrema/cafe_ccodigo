# Implementation Plan: strands-bank-agent

## Overview

Implementação do Bank_CLI em `bank_agent.py`, reaproveitando `parse_args`, `prepare_session_dir` e `run_loop` de `agent_cli.py`. Tarefas com `*` são testes.

## Tasks

- [x] 1. Preparar o projeto
  - Fixar versões exatas em `requirements.txt` e `requirements-dev.txt`
  - Criar `bank_agent.py` com as constantes do design
  - _Requirements: 2.1, 10.5_

- [x] 2. Implementar a conta (funções puras)
  - [x] 2.1 `format_brl` e `parse_amount`
    - _Requirements: 4.2, 5.2, 6.4, 10.2_
  - [x] 2.2 `deposit` e `withdraw` com todas as checagens antes de escrever no estado
    - _Requirements: 4.1–4.6, 5.1–5.5, 7.1–7.3, 10.1_
  - [x] 2.3 `statement`, `balance` e `validate_account`
    - _Requirements: 3.4, 6.1–6.3, 10.6_
  - [x]* 2.4 Testes de propriedade
    - **Properties 1–8**

- [x] 3. Implementar as Bank_Tools
  - `depositar`, `sacar`, `extrato`, `saldo` com `@tool(context=True)`, relógio em `America/Sao_Paulo` e comprovante `[banco]`
  - _Requirements: 8.2, 10.3, 10.8_

- [x] 4. Implementar o agente
  - [x] 4.1 `build_system_prompt` e `ask`
    - _Requirements: 7.4, 7.5, 8.1_
  - [x] 4.2 `build_agent` com `OpenAIResponsesModel` (raciocínio `high`), `SequentialToolExecutor`, `agent_id="banco"` e `FileSessionManager`
    - _Requirements: 2.2–2.4, 3.1, 3.5, 10.2, 10.4_
  - [x]* 4.3 Teste de propriedade do System_Prompt
    - **Property 9**
  - [x]* 4.4 Teste de integração de persistência e isolamento com `agent.tool.*`
    - **Property 10**

- [x] 5. Implementar `main`
  - [x] 5.1 Argumentos, diretório, agente, `validate_account`, boas-vindas e `run_loop(lambda t: ask(agent, t))`
    - _Requirements: 1.1–1.5, 3.2, 3.3, 3.8, 3.9, 9.1, 10.6_
  - [x]* 5.2 Testes de exemplo
    - Saída inicial, sessão inconsistente (código 1, arquivos intactos), comprovante, quatro ferramentas, executor sequencial, versões fixas, ausência de `eval(`/`exec(`

- [x] 6. Atualizar o README
  - Execução, `OPENAI_API_KEY`, `OPENAI_MODEL` (padrão `gpt-6.2-astra`), limites da conta
  - _Requirements: 2.5_

- [x] 7. Checkpoint: `python -m pytest tests` passa (92 testes, incluindo os 19 do agent_cli)

- [x] 9. Nome, senha e confirmação de identidade
  - [x] 9.1 Credentials: validação, scrypt, arquivo `600`, `enroll`, `sign_in`, `contains_password`; nome só com letras
    - _Requirements: 11.1–11.3, 11.7, 11.8, 11.10_
  - [x] 9.2 `Confirmation` e chamada em `deposit` / `withdraw`; ferramentas falham fechadas sem `confirmar`
    - _Requirements: 11.4–11.6_
  - [x] 9.3 `main` e `ask`: cadastro ou entrada antes da conversa; `Olá, <nome>!`; Account sem credenciais; bloqueio de mensagem com a senha; System_Prompt
    - _Requirements: 11.1, 11.3, 11.9–11.11_
  - [x]* 9.4 Testes
    - **Properties 11, 12** e exemplos de `main`

- [x] 10. Protocolos OWASP ASI01–ASI10 no System_Prompt, com teste
  - _Requirements: 12.1, 12.2_

- [ ] 8. Verificação manual com `OPENAI_API_KEY` real
  - Cadastro, nome ou senha errados 3 vezes, confirmação errada em saque, senha digitada no chat, operações normais, 6 depósitos em um minuto, tentativas de burlar limites ou inventar saldo, reabrir a sessão
  - _Requirements: 3.5, 4.5, 7, 10.1, 10.9_
