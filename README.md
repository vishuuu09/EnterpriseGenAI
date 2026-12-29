# EnterpriseGenAI

**An Enterprise-Grade Generative AI Platform for Intelligent Document Processing, Retrieval-Augmented Generation (RAG), and Human-in-the-Loop Workflows.**

[![Python](https://img.shields.io/badge/Python-3.12-blue?logo=python)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-Backend-009688?logo=fastapi)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/React-Frontend-61DAFB?logo=react)](https://react.dev/)
[![Docker](https://img.shields.io/badge/Docker-Containerized-2496ED?logo=docker)](https://www.docker.com/)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

## Overview

EnterpriseGenAI is a full-stack Generative AI application designed to streamline enterprise document workflows through intelligent document ingestion, machine learning-based classification, Retrieval-Augmented Generation (RAG), evaluation, and human approval processes.

The platform combines a Python-based backend with a React frontend to provide a unified environment for managing documents, interacting with a knowledge assistant, reviewing AI-generated outputs, and monitoring application performance.

## Key Features

- **Document Management:** Upload, ingest, and manage enterprise documents.
- **Document Classification:** Machine learning-based document classification.
- **Retrieval-Augmented Generation (RAG):** Retrieve relevant document context and generate context-aware responses.
- **Knowledge Assistant:** Interact with an AI-powered assistant to query the document knowledge base.
- **Human-in-the-Loop (HITL):** Approval and review workflows for controlled AI-assisted operations.
- **Evaluation Framework:** Evaluate retrieval and AI pipeline performance using metrics such as Precision@K, Recall@K, and MRR.
- **Authentication & Authorization:** Secure authentication and role-based access control.
- **Monitoring:** Application monitoring and Prometheus metrics integration.
- **REST APIs:** Modular API architecture built using FastAPI.
- **Containerization:** Docker-based application deployment.

## Technology Stack

| Layer | Technologies |
|---|---|
| Backend | Python, FastAPI |
| Frontend | React, TypeScript, Vite |
| Machine Learning | Scikit-learn |
| Generative AI | RAG, LangChain, LangGraph |
| Vector Database | Qdrant |
| Database | PostgreSQL |
| Authentication | JWT, bcrypt |
| Monitoring | Prometheus |
| Deployment | Docker, Docker Compose |
| Testing | Pytest |

## System Architecture

```text
                 ┌─────────────────────────┐
                 │      React Frontend     │
                 │       TypeScript        │
                 └────────────┬────────────┘
                              │
                              ▼
                 ┌─────────────────────────┐
                 │      FastAPI Backend    │
                 │      REST APIs          │
                 └────────────┬────────────┘
                              │
          ┌───────────────────┼───────────────────┐
          │                   │                   │
          ▼                   ▼                   ▼
   ┌─────────────┐    ┌─────────────┐    ┌─────────────┐
   │ Document    │    │ ML          │    │ Auth &      │
   │ Ingestion   │    │ Classification│  │ RBAC        │
   └──────┬──────┘    └─────────────┘    └─────────────┘
          │
          ▼
   ┌─────────────┐
   │ RAG Pipeline│
   │ Retrieval & │
   │ Generation  │
   └──────┬──────┘
          │
     ┌────┴──────────────┐
     ▼                   ▼
┌───────────┐     ┌───────────────┐
│  Qdrant   │     │ PostgreSQL    │
│  Vectors  │     │ Application   │
│           │     │ Data          │
└───────────┘     └───────────────┘
          │
          ▼
   ┌─────────────┐
   │ Evaluation  │
   │ & Approval  │
   └─────────────┘
```

## Project Structure

```text
EnterpriseGenAI/
│
├── .github/
│   └── workflows/
│       ├── backend.yml
│       └── frontend.yml
│
├── backend/
│   ├── app/
│   │   ├── agents/
│   │   ├── api/
│   │   ├── approvals/
│   │   ├── core/
│   │   ├── evaluation/
│   │   ├── ingestion/
│   │   ├── ml/
│   │   ├── monitoring/
│   │   ├── rag/
│   │   ├── security/
│   │   └── services.py
│   ├── tests/
│   ├── Dockerfile
│   └── pyproject.toml
│
├── frontend/
│   ├── src/
│   │   ├── context/
│   │   └── pages/
│   ├── Dockerfile
│   └── package.json
│
├── memory/
├── .gitignore
├── LICENSE
├── README.md
└── pyproject.toml
```

## Getting Started

### Prerequisites

Install the following tools:

- Python 3.12+
- Node.js and npm
- Docker Desktop
- Git

### 1. Clone the Repository

```bash
git clone https://github.com/vishuuu09/EnterpriseGenAI.git
cd EnterpriseGenAI
```

### 2. Configure Environment Variables

Create local environment configuration files based on the variables required by the backend and frontend.

Configure your database connection, Qdrant connection, authentication secrets, and frontend API URL.

**Never commit `.env` files, passwords, API keys, or other secrets.**

### 3. Start the Application

Use the project's configured Docker Compose setup locally.

```bash
docker compose up --build -d
```

### 4. Access the Application

| Component | Local URL |
|---|---|
| Frontend | http://localhost:3000 |
| Backend API | http://localhost:8000 |
| Swagger API Documentation | http://localhost:8000/docs |
| Backend Health Check | http://localhost:8000/health |

*These URLs assume the corresponding local services and port mappings are configured.*

## Testing

Run backend tests using Pytest:

```bash
cd backend
python -m pytest -v
```

Run frontend checks using the scripts configured in `frontend/package.json`:

```bash
cd frontend
npm install
npm run build
```

## Security

- Keep environment variables and credentials outside source control.
- Use secure authentication secrets.
- Apply role-based access controls to protected operations.
- Avoid committing local databases, uploaded documents, and private datasets.

## Future Improvements

- Advanced multi-agent orchestration.
- Improved retrieval and reranking strategies.
- Expanded LLM evaluation and benchmarking.
- Fine-grained audit trails and approval policies.
- Scalable cloud deployment.
- Enhanced observability and performance optimization.

## Author

**Sai Vishal Mittapalli**

Software Developer | AI & ML Engineer | Generative AI Enthusiast

- GitHub: [@vishuuu09](https://github.com/vishuuu09)
- LinkedIn: [Sai Vishal Mittapalli](https://www.linkedin.com/in/sai-vishal-mittapalli/)

## License

This project is licensed under the MIT License. See the [LICENSE](LICENSE) file for details.

---

**Built with Python, React, and Generative AI by Sai Vishal Mittapalli.**
