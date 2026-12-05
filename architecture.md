
# Architecture – The Outsider

## 1. Overview

`the_outsider` is a Python-based social deduction game where four AI agents interact using locally hosted LLMs through Ollama.

The project explores multi-agent interaction, decision-making, and social deduction.

## 2. Game Execution Flow

```mermaid
flowchart TD
    A([Start]) --> B[Load Configuration]
    B --> C[Initialize Ollama / Qwen]
    C --> D[Create Four Agents]
    D --> E[Assign Roles]
    E --> F[Initialize Agent Context]
    F --> G[Discussion]
    G --> H[LLM Generates Responses]
    H --> I[Exchange Messages]
    I --> J{Discussion Complete?}
    J -->|No| G
    J -->|Yes| K[Voting]
    K --> L[Process Votes]
    L --> M[Determine Winner]
    M --> N[Log Results]
    N --> O([End])
```

## 3. Agent Interaction

```mermaid
flowchart TB
    GE[Game Engine]

    subgraph Agents["Four Independent Agents"]
        A[Agent 1]
        B[Agent 2]
        C[Agent 3]
        D[Agent 4]
    end

    A --> P[Agent Context]
    B --> P
    C --> P
    D --> P

    P --> O[Ollama]
    O --> Q[Qwen Model]
    Q --> R[Generated Responses]
    R --> S[Message Exchange]
    S --> GE

    GE --> Agents
    GE --> V[Voting and Game Rules]
    V --> W[Game Outcome]
```

## 4. Core Components

| Component | Responsibility |
|---|---|
| Game Engine | Game state, rules and execution |
| Agent | Individual agent behaviour and decisions |
| Ollama | Local LLM execution |
| Qwen | Response generation |
| Communication | Agent message exchange |
| Logging | Recording game events and results |

## 5. Execution Flow

1. Initialize the game and load configuration.
2. Create agents and assign roles.
3. Agents interact through LLM-generated responses.
4. Messages and agent context are updated.
5. Agents vote and the game engine determines the outcome.
6. Results are recorded.

## 6. Design

- **Modularity:** Game logic and agent behaviour are separated.
- **Local Execution:** Models run locally through Ollama.
- **Model Flexibility:** Different LLMs can be experimented with.
- **Observability:** Logs help analyse agent interactions and decisions.

