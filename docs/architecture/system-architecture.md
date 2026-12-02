# CodeSentinel AI System Architecture

## Overview

CodeSentinel AI is built as a modern, scalable SaaS platform for AI-powered code reviews. The architecture follows a modular monolith pattern with clear separation of concerns, designed for maintainability and scalability.

## High-Level Architecture

```mermaid
graph TB
    subgraph "Presentation Layer"
        WebUI[Web UI - React]
        Mobile[Mobile App - Future]
        API[Public API]
    end
    
    subgraph "Application Layer"
        Gateway[API Gateway - FastAPI]
        Auth[Authentication Service]
        Org[Organization Service]
        Repo[Repository Service]
        Review[Review Service]
        Analytics[Analytics Service]
    end
    
    subgraph "Background Processing"
        Queue[(Redis Queue)]
        Worker[Celery Worker]
        Tasks[Review Tasks]
    end
    
    subgraph "Data Layer"
        DB[(PostgreSQL)]
        Cache[(Redis Cache)]
        VectorDB[(pgVector - Optional)]
    end
    
    subgraph "External Services"
        GitHub[GitHub API]
        LLM[LLM Providers]
        Analyzers[Static Analyzers]
    end
    
    WebUI --> Gateway
    Mobile --> Gateway
    API --> Gateway
    
    Gateway --> Auth
    Gateway --> Org
    Gateway --> Repo
    Gateway --> Review
    Gateway --> Analytics
    
    Auth --> DB
    Org --> DB
    Repo --> DB
    Review --> DB
    Analytics --> DB
    
    Review --> Queue
    Queue --> Worker
    Worker --> Tasks
    
    Tasks --> GitHub
    Tasks --> LLM
    Tasks --> Analyzers
    
    Analytics --> Cache
    Review --> Cache
    
    Tasks --> VectorDB
```

## Component Details

### 1. Presentation Layer
- **Web UI**: React application with TypeScript, Tailwind CSS, and modern tooling
- **Mobile App**: Planned future expansion for iOS/Android
- **Public API**: RESTful API for third-party integrations

### 2. Application Layer (FastAPI)
- **API Gateway**: Central entry point with routing, CORS, and middleware
- **Authentication Service**: User registration, login, JWT token management
- **Organization Service**: Team management, roles, and permissions
- **Repository Service**: GitHub repository integration and management
- **Review Service**: Core code review orchestration
- **Analytics Service**: Metrics, reporting, and insights

### 3. Background Processing (Celery + Redis)
- **Task Queue**: Redis-based message queue for async processing
- **Workers**: Celery workers for parallel task execution
- **Review Tasks**: Individual review processing units

### 4. Data Layer
- **PostgreSQL**: Primary relational database for all structured data
- **Redis**: Caching, session storage, and queue management
- **pgVector**: Optional vector database for RAG-based context retrieval

### 5. External Services Integration
- **GitHub API**: Repository access, webhooks, and review comments
- **LLM Providers**: OpenAI, Anthropic, Azure OpenAI, local models
- **Static Analyzers**: Semgrep, Bandit, Ruff for code analysis

## Data Flow

### Pull Request Review Workflow

```mermaid
sequenceDiagram
    participant D as Developer
    participant G as GitHub
    participant W as Webhook
    participant Q as Queue
    participant C as Celery Worker
    participant S as Static Analysis
    participant A as AI Analysis
    participant DB as Database
    participant GC as GitHub Comments
    
    D->>G: Create/Update PR
    G->>W: Send Webhook
    W->>DB: Store Event
    W->>Q: Enqueue Review Job
    Q->>C: Process Job
    C->>G: Fetch PR Diff
    C->>S: Run Static Analysis
    C->>A: Run AI Analysis
    S->>DB: Store Static Findings
    A->>DB: Store AI Findings
    C->>DB: Combine & Deduplicate
    C->>GC: Post Review Comments
    C->>DB: Update Job Status
```

### User Authentication Flow

```mermaid
sequenceDiagram
    participant U as User
    participant F as Frontend
    participant B as Backend
    participant DB as Database
    
    U->>F: Enter Credentials
    F->>B: POST /auth/login
    B->>DB: Verify User
    B->>B: Generate Tokens
    B->>F: Return Tokens
    F->>U: Redirect to Dashboard
    
    Note over F,B: Subsequent Requests
    F->>B: Request with JWT
    B->>B: Validate JWT
    B->>DB: Get User Data
    B->>F: Return Response
```

## Technology Stack Justification

### Backend: FastAPI + Python
- **FastAPI**: High performance, async support, automatic docs, type safety
- **Python**: Rich ecosystem for AI/ML, data processing, and web development
- **Async/Await**: Efficient I/O operations, better resource utilization

### Database: PostgreSQL
- **ACID Compliance**: Reliable transactions for financial and user data
- **JSON Support**: Flexible schema for dynamic data
- **Extensions**: pgVector for embeddings, full-text search
- **Mature Ecosystem**: Robust tooling, monitoring, and backup solutions

### Caching & Queue: Redis
- **Performance**: In-memory data store for low-latency operations
- **Versatility**: Caching, sessions, message queue, pub/sub
- **Celery Integration**: Standard Python task queue solution

### Frontend: React + TypeScript
- **Type Safety**: TypeScript prevents runtime errors
- **Ecosystem**: Rich library support, large community
- **Performance**: Virtual DOM, code splitting, modern tooling
- **Developer Experience**: Hot reload, dev tools, testing frameworks

### Containerization: Docker
- **Consistency**: Same environment across development, staging, production
- **Isolation**: Process and dependency isolation
- **Orchestration**: Easy scaling with Docker Compose, Kubernetes

## Scalability Considerations

### Horizontal Scaling
- **Stateless API**: FastAPI instances can be scaled horizontally
- **Database Pooling**: Connection pooling for database efficiency
- **Redis Cluster**: Distributed caching and queue management

### Performance Optimization
- **Caching Strategy**: Multi-level caching (Redis, CDN, browser)
- **Database Indexing**: Strategic indexes for common queries
- **Async Processing**: Background jobs for heavy operations

### Monitoring & Observability
- **Metrics Collection**: Prometheus for system metrics
- **Logging**: Structured logging with correlation IDs
- **Tracing**: Distributed tracing for request flow analysis
- **Alerting**: Proactive monitoring and alerting

## Security Architecture

### Authentication & Authorization
- **JWT Tokens**: Stateless authentication with short-lived access tokens
- **Role-Based Access Control**: Granular permissions at organization/repository level
- **API Keys**: For programmatic access and integrations

### Data Protection
- **Encryption at Rest**: Database encryption for sensitive data
- **Encryption in Transit**: TLS/SSL for all communications
- **Secrets Management**: Environment variables and secret managers

### External Integrations Security
- **GitHub Webhooks**: Signature verification for webhook authenticity
- **API Rate Limiting**: Protection against abuse
- **Input Validation**: Strict validation for all external inputs

## Deployment Architecture

### Development Environment
- **Local Docker Compose**: All services in containers
- **Hot Reload**: Live code updates for rapid development
- **Test Data**: Seed data for development and testing

### Production Environment (Free Tier)
- **Backend**: Railway.app or Render.com with PostgreSQL
- **Frontend**: Vercel or Netlify with CDN
- **Database**: Railway PostgreSQL or Supabase
- **Redis**: Upstash Redis or Redis Cloud
- **CI/CD**: GitHub Actions for automated deployments

## Future Extensions

### Planned Enhancements
1. **Multi-language Support**: Beyond Python to JavaScript, Java, Go, etc.
2. **Advanced RAG**: Better context retrieval with embeddings
3. **Custom Rules**: User-defined analysis rules
4. **CI/CD Integration**: Direct integration with GitHub Actions, Jenkins, etc.
5. **Team Collaboration**: Real-time collaboration features
6. **Advanced Analytics**: Machine learning insights on code quality trends

### Architecture Evolution
- **Microservices**: If scale requires, split into dedicated services
- **Event-Driven Architecture**: For better decoupling
- **Multi-region Deployment**: For global low-latency access

---

*This architecture document provides a foundation for development and serves as a reference for technical decisions and scaling considerations.*