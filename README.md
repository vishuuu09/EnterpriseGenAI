# EnterpriseGenAI

A complete enterprise-quality Generative AI application for document processing, classification, retrieval-augmented generation (RAG), and AI-powered assistance.

## Overview

EnterpriseGenAI is a full-stack application that enables organizations to upload, process, and interact with documents using advanced AI/ML pipelines. The system provides:

- **Document Ingestion**: PDF, DOCX, TXT, and CSV file processing with text extraction and cleaning
- **Machine Learning Classification**: Automated document categorization using TF-IDF + Logistic Regression
- **Vector Search**: Semantic retrieval using Sentence Transformers and Qdrant vector store
- **RAG Pipeline**: Grounded answer generation with reranking and no-evidence handling
- **LangGraph Agents**: Multi-step workflows for query processing and task automation
- **Human-in-the-Loop Approval**: Audit-tracked approval/rejection workflows
- **Evaluation Pipeline**: Comprehensive metrics (Precision@K, Recall@K, MRR) and answer quality assessment
- **Authentication & RBAC**: JWT-based auth with role-based access control
- **Monitoring**: Prometheus metrics and structured logging

## Technology Stack

### Backend
- **FastAPI** with Python 3.12+
- **SQLAlchemy** ORM with Alembic migrations
- **PostgreSQL** for relational data
- **Qdrant** for vector storage
- **LangChain** + **LangGraph** for agent workflows
- **Sentence Transformers** for embeddings
- **Scikit-learn** for ML pipeline (TF-IDF + Logistic Regression)
- **JWT** authentication with bcrypt password hashing
- **Pydantic** schemas for request/response validation

### Frontend
- **React** + **TypeScript** + **Vite**
- **MUI** (Material-UI) for UI components
- **React Router** for navigation
- **Axios** for API calls

### DevOps
- **Docker Compose** for local development
- **GitHub Actions** for CI/CD
- **Prometheus** metrics exposure

## Project Structure

```
EnterpriseGenAI/
├── backend/                    # FastAPI backend application
│   ├── app/                    # Application code
│   │   ├── api/                # API routes
│   │   ├── core/               # Core configs and utilities
│   │   ├── models.py           # SQLAlchemy models
│   │   ├── schemas.py          # Pydantic schemas
│   │   ├── security/           # Auth and JWT
│   │   ├── services.py         # Business logic
│   │   ├── ingestion/          # Document processing
│   │   ├── ml/                 # ML classification
│   │   ├── rag/                # RAG pipeline
│   │   ├── approvals/          # Human-in-the-loop
│   │   ├── evaluation/         # Evaluation metrics
│   │   └── agents/             # LangGraph workflows
│   ├── Dockerfile              # Backend container
│   └── pyproject.toml          # Dependencies
├── frontend/                   # React TypeScript frontend
│   ├── src/
│   │   ├── main.tsx            # Application entry point
│   │   ├── context/AuthContext.tsx  # Auth state management
│   │   └── pages/              # Page components
│   ├── Dockerfile              # Frontend container
│   └── package.json            # Frontend dependencies
├── docker-compose.yml          # Local development environment
├── .env.example                # Environment variables template
└── .github/workflows/          # CI/CD pipelines
```

## 14-Phase Build Plan

The project was built across 14 phases covering:

1. Project scaffolding and configuration
2. Database models and Alembic migrations
3. Authentication and authorization (JWT + bcrypt)
4. Document ingestion pipeline (PDF/DOCX/TXT/CSV)
5. ML classification pipeline (TF-IDF + Logistic Regression)
6. Vector embeddings and RAG pipeline
7. LangGraph multi-agent workflows
8. Human-in-the-loop approval system
9. Evaluation pipeline with metrics
10. REST API with all endpoints
11. React frontend with Vite/TypeScript
12. Authentication flow in frontend
13. Docker and CI/CD setup
14. Documentation and final review

## Quick Start

### Prerequisites

- Windows 11 or macOS/Linux
- Python 3.12+
- Node.js v22+
- Docker Desktop (for containerized deployment)
- Git

### Local Development

1. **Clone the repository**
   ```bash
   git clone <repository-url>
   cd EnterpriseGenAI
   ```

2. **Set up environment variables**
   ```bash
   cp .env.example .env
   # Edit .env with your configuration
   ```

3. **Start infrastructure services**
   ```bash
   docker compose up -d
   # This starts PostgreSQL and Qdrant
   ```

4. **Install backend dependencies**
   ```bash
   cd backend
   uv sync
   ```

5. **Initialize the database**
   ```bash
   cd ..
   python -m backend.app.core.database create_tables
   ```

6. **Start the backend server**
   ```bash
   uv run backend.app.main:app
   # or: uvicorn backend.app.main:app --host 0.0.0.0 --port 8000
   ```

7. **Start the frontend development server**
   ```bash
   cd frontend
   npm install
   npm run dev
   ```

8. **Access the application**
   - Frontend: http://localhost:5173
   - Backend API: http://localhost:8000
   - API Docs: http://localhost:8000/docs
   - Qdrant Dashboard: http://localhost:6333

### Default Accounts

- **Admin**: admin@example.com / password123
- **User**: user@example.com / password123
- **Reviewer**: reviewer@example.com / password123

## API Endpoints

### Authentication
- `POST /api/v1/auth/login` - Login
- `POST /api/v1/auth/register` - Register
- `POST /api/v1/auth/refresh` - Refresh token

### Documents
- `GET /api/v1/documents` - List documents
- `POST /api/v1/documents` - Upload document
- `GET /api/v1/documents/{id}` - Get document details
- `DELETE /api/v1/documents/{id}` - Delete document

### RAG Query
- `POST /api/v1/rag/query` - Submit query

### Approvals
- `GET /api/v1/approvals/pending` - List pending approvals
- `POST /api/v1/approvals/{id}/approve` - Approve request
- `POST /api/v1/approvals/{id}/reject` - Reject request

### Evaluation
- `GET /api/v1/evaluation/metrics` - Get evaluation metrics

### Monitoring
- `GET /api/v1/metrics` - Get system metrics

## Security

EnterpriseGenAI follows these security practices:

- **Password hashing**: bcrypt with automatic salt generation
- **JWT tokens**: Short-lived access tokens (30 min) with refresh flow
- **Role-based access**: admin, reviewer, user roles
- **Input validation**: Pydantic schemas validate all API inputs
- **CORS**: Configured for local development and production
- **File sanitization**: Uploaded files are sanitized to prevent path traversal
- **Query sanitization**: SQL injection prevention through parameterized queries

## No-PHP Compliance

This project is company-neutral and does not contain:
- Any company names or branding
- Job titles or recruitment references
- Salary or compensation information
- Proprietary vendor lock-in

All code and documentation are generic and can be adapted for any organization.

## Testing

### Backend Tests
```bash
cd backend
python -m pytest tests/ -v
```

### Frontend Tests
```bash
cd frontend
npm test
```

### Test Coverage Areas
- Authentication flow (login, register, token validation)
- Document upload and processing
- RAG query processing
- Classification pipeline
- Approval workflow
- Evaluation metrics computation

## CI/CD

The project includes GitHub Actions workflows for:

- **Backend CI**: Linting, testing, security scanning
- **Frontend CI**: Linting, testing, type checking
- **Backend Docker**: Build and push Docker images
- **Frontend Docker**: Build and push Docker images

Workflows are located in `.github/workflows/`.

## License

This project is licensed under the MIT License - see the LICENSE file for details.

## Contact

For questions and support, please refer to the issue tracker or contact the project maintainers.