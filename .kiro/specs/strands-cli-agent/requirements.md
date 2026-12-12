# Requirements Document

## Introduction

Este documento especifica um agente de IA simples, escrito em Python, que usa o AWS Strands Agents SDK. O usuário conversa com o agente de forma interativa pela linha de comando. A memória da conversa é persistida entre execuções por meio do gerenciador de sessão baseado em arquivos do Strands.

## Glossary

- **Agent_CLI**: Aplicação Python de linha de comando que hospeda o Strands_Agent e o loop interativo.
- **Strands_Agent**: Instância de `Agent` do AWS Strands Agents SDK usada para processar as mensagens do usuário.
- **File_Session_Manager**: Componente `FileSessionManager` do Strands que persiste mensagens e estado do agente em arquivos no disco.
- **Session_ID**: Identificador textual de uma sessão de conversa, usado para salvar e restaurar a memória.
- **Session_Directory**: Diretório local onde o File_Session_Manager grava os arquivos de sessão.
- **User_Input**: Linha de texto digitada pelo usuário no terminal.
- **Exit_Command**: Um dos comandos `sair`, `exit` ou `quit` digitados pelo usuário para encerrar o Agent_CLI.

## Requirements

### Requirement 1: Conversa interativa no terminal

**User Story:** Como usuário, quero conversar com um agente de IA pelo terminal, para obter respostas sem precisar de uma interface gráfica.

#### Acceptance Criteria

1. WHEN o usuário inicia o Agent_CLI, THE Agent_CLI SHALL exibir uma mensagem de boas-vindas com a instrução para encerrar usando um Exit_Command.
2. WHILE o Agent_CLI está em execução, THE Agent_CLI SHALL exibir um prompt e aguardar uma User_Input.
3. WHEN o usuário envia uma User_Input não vazia, THE Agent_CLI SHALL enviar o texto ao Strands_Agent e exibir a resposta no terminal.
4. WHEN a resposta do Strands_Agent é exibida, THE Agent_CLI SHALL retornar ao prompt para a próxima User_Input.

### Requirement 2: Memória de sessão em arquivos

**User Story:** Como usuário, quero que o agente lembre a conversa entre execuções, para continuar um assunto depois de fechar o programa.

#### Acceptance Criteria

1. THE Agent_CLI SHALL criar o Strands_Agent com um File_Session_Manager.
2. THE Agent_CLI SHALL configurar o File_Session_Manager para gravar os arquivos de sessão no Session_Directory.
3. WHEN o usuário inicia o Agent_CLI com um Session_ID que já possui dados no Session_Directory, THE Agent_CLI SHALL restaurar as mensagens anteriores dessa sessão no Strands_Agent.
4. WHEN o usuário inicia o Agent_CLI com um Session_ID sem dados no Session_Directory, THE Agent_CLI SHALL iniciar uma conversa nova com esse Session_ID.
5. WHEN o Strands_Agent processa uma mensagem, THE File_Session_Manager SHALL persistir a mensagem e a resposta no Session_Directory.

### Requirement 3: Seleção de sessão

**User Story:** Como usuário, quero escolher a sessão que vou usar, para manter conversas separadas por assunto.

#### Acceptance Criteria

1. WHERE o usuário informa o argumento `--session` na linha de comando, THE Agent_CLI SHALL usar o valor informado como Session_ID.
2. WHERE o usuário não informa o argumento `--session`, THE Agent_CLI SHALL usar o Session_ID padrão `default`.
3. WHERE o usuário informa o argumento `--session-dir`, THE Agent_CLI SHALL usar o valor informado como Session_Directory.
4. WHERE o usuário não informa o argumento `--session-dir`, THE Agent_CLI SHALL usar o diretório `./sessions` como Session_Directory.
5. WHEN o Agent_CLI inicia, THE Agent_CLI SHALL exibir o Session_ID em uso.

### Requirement 4: Encerramento limpo

**User Story:** Como usuário, quero encerrar o programa de forma limpa, para sair sem erros e sem perder a conversa.

#### Acceptance Criteria

1. WHEN o usuário digita um Exit_Command, THE Agent_CLI SHALL encerrar o loop interativo e terminar com código de saída 0.
2. WHEN o usuário envia uma entrada vazia ou só com espaços, THE Agent_CLI SHALL ignorar a entrada e exibir o prompt novamente.
3. WHEN o usuário interrompe o programa com Ctrl+C ou Ctrl+D, THE Agent_CLI SHALL exibir uma mensagem de despedida e terminar com código de saída 0.

### Requirement 5: Tratamento de erros

**User Story:** Como usuário, quero receber mensagens de erro claras, para entender e corrigir problemas de configuração ou de execução.

#### Acceptance Criteria

1. IF o Strands_Agent lança uma exceção ao processar uma User_Input, THEN THE Agent_CLI SHALL exibir uma mensagem de erro com a descrição da exceção e retornar ao prompt.
2. IF o Agent_CLI não consegue acessar ou criar o Session_Directory, THEN THE Agent_CLI SHALL exibir uma mensagem de erro indicando o caminho e terminar com código de saída diferente de 0.
3. IF o Session_ID informado contém caracteres de separador de caminho, THEN THE Agent_CLI SHALL exibir uma mensagem de erro de Session_ID inválido e terminar com código de saída diferente de 0.

### Requirement 6: Projeto mínimo

**User Story:** Como desenvolvedor, quero um projeto Python mínimo e fácil de executar, para rodar o agente com poucos passos.

#### Acceptance Criteria

1. THE Agent_CLI SHALL ser implementado em um único módulo Python executável com `python`.
2. THE Agent_CLI SHALL declarar a dependência `strands-agents[openai]` em um arquivo `requirements.txt`.
3. THE Agent_CLI SHALL usar o provedor OpenAI do Strands, lendo a chave de `OPENAI_API_KEY` e o modelo de `OPENAI_MODEL` (padrão `gpt-4o-mini`).
4. THE Agent_CLI SHALL incluir um arquivo README com os comandos de instalação e execução.
