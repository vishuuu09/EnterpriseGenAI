
import React, { useState } from 'react';
import { useAuth } from '../context/AuthContext';
import { useNavigate } from 'react-router-dom';
import {
  Typography,
  Button,
  Alert,
  TextField,
  Paper,
  Chip,
  Box,
} from '@mui/material';

const API_BASE_URL =
  (import.meta as any).env?.VITE_API_URL ||
  'http://localhost:8000/api/v1';

interface Source {
  document_id: number;
  chunk_id: number | null;
  page_number: number;
  chunk_index: number;
  similarity_score: number;
  content_preview: string;
}

interface RagResponse {
  answer: string;
  sources: Source[];
  context?: string;
  retrieval_metadata?: {
    query: string;
    chunks_retrieved: number;
    evidence_found: boolean;
    top_k?: number;
    embedding_model?: string;
    avg_similarity?: number;
  };
  citation_info?: Array<Record<string, unknown>>;
}

const KnowledgeAssistantPage: React.FC = () => {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  const [query, setQuery] = useState('');
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<RagResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();

    const trimmedQuery = query.trim();

    if (!trimmedQuery || loading) return;

    setLoading(true);
    setError(null);
    setResult(null);

    try {
      const token = localStorage.getItem('auth_token');

      if (!token) {
        logout();
        navigate('/login');
        return;
      }

      const url =
        `${API_BASE_URL}/rag/query?query=${encodeURIComponent(trimmedQuery)}`;

      const apiResponse = await fetch(url, {
        method: 'POST',
        headers: {
          Authorization: `Bearer ${token}`,
          Accept: 'application/json',
        },
      });

      if (apiResponse.status === 401) {
        logout();
        navigate('/login');
        setError('Session expired. Please login again.');
        return;
      }

      if (apiResponse.status === 403) {
        throw new Error(
          'Not authorized to access the Knowledge Assistant.'
        );
      }

      const contentType =
        apiResponse.headers.get('content-type') || '';

      if (!contentType.includes('application/json')) {
        throw new Error(
          'The server returned HTML instead of JSON. Check the API URL.'
        );
      }

      const data = await apiResponse.json();

      if (!apiResponse.ok) {
        throw new Error(
          data.detail || 'Failed to process your question.'
        );
      }

      if (typeof data.answer !== 'string') {
        throw new Error(
          'Unexpected backend response: answer field is missing or invalid.'
        );
      }

      setResult({
        answer: data.answer,
        sources: Array.isArray(data.sources) ? data.sources : [],
        context: data.context,
        retrieval_metadata: data.retrieval_metadata,
        citation_info: data.citation_info,
      });
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : 'Failed to process your question.'
      );
    } finally {
      setLoading(false);
    }
  };

  if (!user.isAuthenticated) {
    return (
      <nav style={{ padding: '20px' }}>
        <Button
          variant="contained"
          onClick={() => navigate('/login')}
        >
          Login
        </Button>
      </nav>
    );
  }

  return (
    <main style={{ padding: '20px', maxWidth: '1000px' }}>
      <Typography variant="h4" gutterBottom>
        Knowledge Assistant
      </Typography>

      <Typography color="text.secondary" sx={{ mb: 3 }}>
        Ask questions about your uploaded documents.
      </Typography>

      {error && (
        <Alert severity="error" sx={{ mb: 2 }}>
          {error}
        </Alert>
      )}

      <form
        onSubmit={handleSubmit}
        style={{
          display: 'flex',
          gap: '12px',
          marginBottom: '24px',
        }}
      >
        <TextField
          fullWidth
          label="Ask a question about your documents"
          variant="outlined"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          disabled={loading}
        />

        <Button
          type="submit"
          variant="contained"
          disabled={loading || !query.trim()}
        >
          {loading ? 'Sending...' : 'Send'}
        </Button>
      </form>

      {loading && (
        <Typography sx={{ mt: 2 }}>
          Retrieving relevant documents and processing your question...
        </Typography>
      )}

      {result && (
        <Box sx={{ mt: 3 }}>
          <Paper elevation={1} sx={{ p: 3, mb: 2 }}>
            <Typography variant="h6" gutterBottom>
              Answer
            </Typography>

            <Typography
              variant="body1"
              sx={{ whiteSpace: 'pre-wrap' }}
            >
              {result.answer}
            </Typography>

            {result.retrieval_metadata && (
              <Box sx={{ mt: 2, display: 'flex', gap: 1, flexWrap: 'wrap' }}>
                <Chip
                  size="small"
                  label={`Chunks retrieved: ${result.retrieval_metadata.chunks_retrieved}`}
                />
                <Chip
                  size="small"
                  color={
                    result.retrieval_metadata.evidence_found
                      ? 'success'
                      : 'warning'
                  }
                  label={
                    result.retrieval_metadata.evidence_found
                      ? 'Evidence found'
                      : 'Insufficient evidence'
                  }
                />
              </Box>
            )}
          </Paper>

          <Paper elevation={1} sx={{ p: 3 }}>
            <Typography variant="h6" gutterBottom>
              Retrieved Sources ({result.sources.length})
            </Typography>

            {result.sources.length === 0 ? (
              <Typography color="text.secondary">
                No source chunks were retrieved.
              </Typography>
            ) : (
              result.sources.map((source, index) => (
                <Box
                  key={`${source.document_id}-${source.chunk_id ?? index}`}
                  sx={{
                    mb: 2,
                    pb: 2,
                    borderBottom:
                      index < result.sources.length - 1
                        ? '1px solid #ddd'
                        : 'none',
                  }}
                >
                  <Typography variant="subtitle2">
                    Document ID: {source.document_id}
                  </Typography>

                  <Typography variant="body2" color="text.secondary">
                    Chunk: {source.chunk_id ?? 'N/A'} | Page:{' '}
                    {source.page_number} | Similarity:{' '}
                    {Number(source.similarity_score).toFixed(3)}
                  </Typography>

                  <Typography
                    variant="body2"
                    sx={{ mt: 1, whiteSpace: 'pre-wrap' }}
                  >
                    {source.content_preview}
                  </Typography>
                </Box>
              ))
            )}
          </Paper>
        </Box>
      )}
    </main>
  );
};

export default KnowledgeAssistantPage;
