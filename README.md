# Agente CLI com Strands e OpenAI

Agente de IA interativo no terminal, feito com o AWS Strands Agents SDK e um modelo da OpenAI. A conversa fica salva em arquivos e é retomada na próxima execução.

## Requisitos

- Python 3.10+
- Uma chave da API da OpenAI

## Instalação

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Execução

```bash
export OPENAI_API_KEY="sua-chave"
python agent_cli.py
```

Opções:

- `--session NOME`: sessão a usar (padrão `default`). Cada sessão tem sua própria memória.
- `--session-dir CAMINHO`: onde os arquivos de sessão são gravados (padrão `./sessions`).
- `OPENAI_MODEL` (variável de ambiente): modelo da OpenAI (padrão `gpt-4o-mini`).

Para sair, digite `sair`, `exit` ou `quit`, ou use Ctrl+C / Ctrl+D.

## Testes

```bash
pip install -r requirements-dev.txt
python -m pytest tests
```

Os testes não chamam a API da OpenAI.

## Agente bancário

`bank_agent.py` é um agente bancário com uma conta em reais por sessão, que começa em R$ 0,00. Ele tem quatro ferramentas: depósito, saque, extrato e saldo. O saldo e o histórico ficam no estado da sessão e só as ferramentas os alteram; cada operação imprime um comprovante `[banco]` gerado pelo próprio programa.

```bash
export OPENAI_API_KEY="sua-chave"
export OPENAI_MODEL="gpt-6.2-astra"   # opcional, este é o padrão
python bank_agent.py --session minha-conta
```

O modelo é usado pela API Responses da OpenAI com raciocínio `high`. As opções `--session` e `--session-dir` são as mesmas do agente genérico.

Limites:

- R$ 10.000,00 por depósito ou saque
- Saldo máximo de R$ 999.999,99; saque só até o saldo disponível
- No máximo 5 depósitos em qualquer janela de 60 segundos

Se os dados de uma sessão salva estiverem inconsistentes, o programa não inicia e não altera os arquivos.

Nome, senha e confirmação:

- Na primeira abertura de uma sessão, o programa pede seu nome (2 a 32 letras, acentos permitidos, sem espaços ou números) e uma senha (8 a 128 caracteres, digitada duas vezes). Nas aberturas seguintes, pede nome e senha; após 3 erros, encerra. O nome diferencia maiúsculas de minúsculas.
- Cada depósito e saque é confirmado com nome e senha, pedidos pelo próprio programa no terminal, nunca pelo agente. Após 3 confirmações erradas, depósitos e saques ficam bloqueados até reiniciar e entrar de novo.
- A senha nunca vai para o modelo: é lida sem eco, guardada só como hash scrypt em `session_<id>/credenciais.json` (modo `600`) e, se aparecer numa mensagem, a mensagem não é enviada.
- O prompt de sistema traz os protocolos de segurança do OWASP Top 10 for Agentic Applications 2026 (ASI01–ASI10), como segunda camada além das proteções em código.
- Não há recuperação de senha: quem perde a senha perde o acesso àquela sessão.
