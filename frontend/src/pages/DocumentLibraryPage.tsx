
/* Document library page - lists user's documents */

import React, { useEffect, useState, useCallback } from 'react';
import { useAuth } from '../context/AuthContext';
import { useNavigate } from 'react-router-dom';

import {
  Typography,
  Button,
  Table,
  TableRow,
  TableCell,
  TableContainer,
  TableHead,
  TableBody,
  Paper,
  Box,
  Alert,
  Avatar,
  Chip,
  CircularProgress,
} from '@mui/material';

import { FileDownload as DownloadIcon } from '@mui/icons-material';

const API_BASE_URL =
  (import.meta as any).env?.VITE_API_URL ||
  'http://localhost:8000/api/v1';

type DocumentData = {
  id: number;
  filename: string;
  original_filename: string;
  file_type: string;
  file_size: number;
  status: string;
  page_count: number | null;
  created_at: string;
};

const getStatusColor = (
  status: string
): 'primary' | 'secondary' | 'error' | 'info' => {
  const statusMap: Record<
    string,
    'primary' | 'secondary' | 'error' | 'info'
  > = {
    Uploaded: 'info',
    Processing: 'secondary',
    Completed: 'primary',
    Failed: 'error',
  };

  return statusMap[status] || 'secondary';
};

const DocumentLibraryPage: React.FC = () => {
  const { user, login, checkAuth } = useAuth();
  const navigate = useNavigate();

  // All React hooks are declared before conditional returns.
  const [documents, setDocuments] = useState<DocumentData[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    void checkAuth();
  }, []);

  const fetchDocuments = useCallback(async () => {
    if (!user.isAuthenticated) {
      setLoading(false);
      return;
    }

    setLoading(true);
    setError(null);

    try {
      const token = localStorage.getItem('auth_token');

      if (!token) {
        setError('Session expired. Please login again.');
        setLoading(false);
        return;
      }

      const response = await fetch(`${API_BASE_URL}/documents`, {
        method: 'GET',
        headers: {
          Accept: 'application/json',
          Authorization: `Bearer ${token}`,
        },
      });

      if (response.status === 401) {
        localStorage.removeItem('auth_token');
        setError('Session expired. Please login again.');
        login('', '');
        navigate('/login');
        return;
      }

      if (response.status === 403) {
        setError('You are not authorized to access documents.');
        return;
      }

      const contentType = response.headers.get('content-type') || '';

      if (!contentType.includes('application/json')) {
        const responseText = await response.text();

        throw new Error(
          `Expected JSON but received ${contentType || 'unknown content type'}. ` +
          `HTTP ${response.status}. Response: ${responseText.substring(0, 150)}`
        );
      }

      const data = await response.json();

      if (!response.ok) {
        throw new Error(
          data.detail || `Failed to fetch documents (HTTP ${response.status})`
        );
      }

      setDocuments(
        Array.isArray(data.documents) ? data.documents : []
      );
    } catch (e: unknown) {
      const message =
        e instanceof Error
          ? e.message
          : 'Failed to fetch documents. Please try again.';

      setError(message);
    } finally {
      setLoading(false);
    }
  }, [user.isAuthenticated, navigate]);

  useEffect(() => {
    if (user.isAuthenticated) {
      void fetchDocuments();
    }
  }, [user.isAuthenticated, fetchDocuments]);

  const refreshDocuments = () => {
    void fetchDocuments();
  };

  if (!user.isAuthenticated) {
    return (
      <Box sx={{ p: 3 }}>
        <Typography variant="h6" gutterBottom>
          Please log in to access your documents.
        </Typography>

        <Button
          variant="contained"
          onClick={() => navigate('/login')}
        >
          Login
        </Button>
      </Box>
    );
  }

  return (
    <Box component="main" sx={{ p: 3 }}>
      <Typography variant="h4" gutterBottom>
        Document Library
      </Typography>

      {error && (
        <Alert
          severity="error"
          sx={{ mb: 2 }}
          action={
            <Button
              color="inherit"
              size="small"
              onClick={refreshDocuments}
            >
              Retry
            </Button>
          }
        >
          {error}
        </Alert>
      )}

      <Box sx={{ display: 'flex', gap: 1, mb: 3 }}>
        <Button
          variant="contained"
          onClick={() => navigate('/documents/upload')}
        >
          <DownloadIcon sx={{ mr: 1 }} />
          Upload Document
        </Button>

        <Button
          variant="outlined"
          onClick={refreshDocuments}
          disabled={loading}
        >
          Refresh
        </Button>
      </Box>

      {loading && (
        <Box
          sx={{
            mt: 3,
            display: 'flex',
            alignItems: 'center',
            gap: 2,
          }}
        >
          <CircularProgress size={24} />
          <Typography>Loading documents...</Typography>
        </Box>
      )}

      {!loading && !error && documents.length === 0 && (
        <Box sx={{ mt: 4, textAlign: 'center' }}>
          <Typography variant="body1">
            No documents found.
          </Typography>

          <Button
            variant="outlined"
            sx={{ mt: 2 }}
            onClick={() => navigate('/documents/upload')}
          >
            Upload First Document
          </Button>
        </Box>
      )}

      {!loading && documents.length > 0 && (
        <TableContainer component={Paper}>
          <Table>
            <TableHead>
              <TableRow>
                <TableCell>Filename</TableCell>
                <TableCell>Type</TableCell>
                <TableCell>Pages</TableCell>
                <TableCell>Status</TableCell>
                <TableCell>Actions</TableCell>
              </TableRow>
            </TableHead>

            <TableBody>
              {documents.map((doc) => (
                <TableRow key={doc.id}>
                  <TableCell>
                    <Box
                      sx={{
                        display: 'flex',
                        alignItems: 'center',
                        gap: 1,
                      }}
                    >
                      <Avatar>
                        {doc.original_filename
                          ?.substring(0, 2)
                          .toUpperCase()}
                      </Avatar>

                      <Typography component="span">
                        {doc.original_filename}
                      </Typography>
                    </Box>
                  </TableCell>

                  <TableCell>
                    <Chip
                      label={doc.file_type?.toUpperCase() || 'UNKNOWN'}
                      size="small"
                    />
                  </TableCell>

                  <TableCell>
                    {doc.page_count ?? 0}
                  </TableCell>

                  <TableCell>
                    <Chip
                      label={doc.status?.toUpperCase() || 'UNKNOWN'}
                      color={getStatusColor(doc.status)}
                      size="small"
                    />
                  </TableCell>

                  <TableCell>
                    <Button
                      variant="text"
                      size="small"
                      onClick={() =>
                        navigate(`/documents/${doc.id}`)
                      }
                    >
                      View
                    </Button>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </TableContainer>
      )}
    </Box>
  );
};

export default DocumentLibraryPage;
