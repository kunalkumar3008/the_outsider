# initialization
flowchart TD
    A([Start Game]) --> B[Load Configuration]
    B --> C[Initialize Ollama / Qwen]
    C --> D[Create Four Agents]
    D --> E[Assign Roles]
    E --> F[Three Insiders Receive Secret Word]
    E --> G[One Outsider Does Not Receive Secret]

    F --> H[Initialize Individual Agent Memories]
    G --> H

    H --> I[Start Discussion]
    I --> J[Agents Generate Messages Using LLM]
    J --> K[Private Messages Exchanged]
    K --> L[Update Individual Histories]
    L --> M[Update Beliefs and Trust]
    M --> N{Discussion Complete?}
    N -->|No| I
    N -->|Yes| O[Each Agent Casts Vote]
    O --> P[Validate and Count Votes]
    P --> Q{Outsider Identified?}

    Q -->|No| R[Insiders Win]
    Q -->|Yes| S[Outsider Gets Chance to Guess Secret]
    S --> T{Correct Guess?}
    T -->|Yes| U[Outsider Wins]
    T -->|No| V[Insiders Win]

    R --> W[Calculate Scores and Log Results]
    U --> W
    V --> W
    W --> X([End Game])
    
    
# interaction

flowchart TB
    GE[Game Engine]

    subgraph Agents["Four Independent Agents"]
        A[Alex]
        B[Sam]
        C[Jordan]
        D[Taylor]
    end

    subgraph Internal["Each Agent's Internal State"]
        P[Role and Available Information]
        H[Individual Message History]
        M[Beliefs and Trust]
        PR[Prompt Construction]
    end

    subgraph LLM["Local LLM Execution"]
        O[Ollama]
        Q[Qwen Model]
        O --> Q
    end

    GE --> A
    GE --> B
    GE --> C
    GE --> D

    A --> P
    B --> P
    C --> P
    D --> P

    P --> H
    H --> M
    M --> PR

    PR --> O
    Q --> RESP[Generated Agent Response]

    RESP --> COMM[Private Message System]
    COMM --> A
    COMM --> B
    COMM --> C
    COMM --> D

    COMM --> GE
    GE --> VOTE[Voting and Rule Validation]
    VOTE --> GE
    GE --> RESULT[Game Outcome and Scoring]
