import React, { useState } from 'react';
import { useAuth } from '../context/AuthContext';
import { useNavigate } from 'react-router-dom';
import {
  Card,
  CardContent,
  Typography,
  Button,
  Alert,
  CircularProgress,
} from '@mui/material';
import { Upload as UploadIcon } from '@mui/icons-material';

const API_BASE_URL =
  (import.meta as any).env?.VITE_API_URL ||
  'http://localhost:8000/api/v1';

const DocumentUploadPage: React.FC = () => {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  const [loading, setLoading] = useState(false);
  const [status, setStatus] = useState<string | null>(null);
  const [isError, setIsError] = useState(false);

  const handleUpload = async (
    event: React.ChangeEvent<HTMLInputElement>
  ) => {
    const file = event.target.files?.[0];
    if (!file) return;

    // Allow selecting the same file again.
    event.target.value = '';

    const allowedExtensions = ['pdf', 'docx', 'txt', 'csv'];
    const extension = file.name.split('.').pop()?.toLowerCase() || '';

    if (!allowedExtensions.includes(extension)) {
      setIsError(true);
      setStatus('Unsupported file format. Select PDF, DOCX, TXT, or CSV.');
      return;
    }

    const token = localStorage.getItem('auth_token');

    if (!token) {
      logout();
      navigate('/login', { replace: true });
      return;
    }

    setLoading(true);
    setStatus(null);
    setIsError(false);

    try {
      const formData = new FormData();
      formData.append('file', file);

      const response = await fetch(
        `${API_BASE_URL}/documents/upload`,
        {
          method: 'POST',
          headers: {
            Authorization: `Bearer ${token}`,
          },
          body: formData,
        }
      );

      const responseText = await response.text();

      let result: any = {};

      try {
        result = responseText ? JSON.parse(responseText) : {};
      } catch {
        throw new Error(
          `Server returned an unexpected response (HTTP ${response.status}). Check the backend API URL.`
        );
      }

      if (response.status === 401) {
        logout();
        navigate('/login', { replace: true });
        throw new Error('Your session expired. Please sign in again.');
      }

      if (response.status === 403) {
        throw new Error('You are not authorized to upload documents.');
      }

      if (!response.ok) {
        throw new Error(
          result.detail || `Upload failed with HTTP ${response.status}.`
        );
      }

      setIsError(false);
      setStatus(
        `Document uploaded successfully! Status: ${result.status || 'Uploaded'}`
      );

      // Navigate to library after a brief delay so the user sees the success status
      setTimeout(() => {
        navigate('/documents/library');
      }, 1500);

    } catch (error) {
      setIsError(true);
      setStatus(
        error instanceof Error ? error.message : 'Document upload failed.'
      );
    } finally {
      setLoading(false);
    }
  };

  if (!user.isAuthenticated) {
    return (
      <main style={{ padding: '20px' }}>
        <Alert severity="warning">
          Please sign in to upload documents.
        </Alert>
        <Button
          variant="contained"
          onClick={() => navigate('/login')}
          style={{ marginTop: '15px' }}
        >
          Login
        </Button>
      </main>
    );
  }

  return (
    <main style={{ padding: '24px' }}>
      <Typography variant="h4" gutterBottom>
        Document Upload
      </Typography>

      <Typography variant="body1" color="text.secondary" gutterBottom>
        Upload documents to your enterprise knowledge workspace.
      </Typography>

      {status && (
        <Alert
          severity={isError ? 'error' : 'success'}
          style={{ marginBottom: '20px' }}
        >
          {status}
        </Alert>
      )}

      <Card style={{ width: '100%', maxWidth: '600px' }}>
        <CardContent style={{ padding: '28px' }}>
          <Typography variant="h6" gutterBottom>
            Upload a Business Document
          </Typography>

          <Typography
            variant="body2"
            color="text.secondary"
            style={{ marginBottom: '20px' }}
          >
            Supported formats: PDF, DOCX, TXT, CSV
          </Typography>

          <Button
            variant="contained"
            component="label"
            disabled={loading}
            startIcon={<UploadIcon />}
          >
            Select File
            <input
              type="file"
              hidden
              accept=".pdf,.docx,.txt,.csv"
              onChange={handleUpload}
            />
          </Button>

          {loading && (
            <div style={{ marginTop: '20px' }}>
              <CircularProgress size={28} />
              <Typography variant="body2" style={{ marginTop: '8px' }}>
                Uploading document...
              </Typography>
            </div>
          )}
        </CardContent>
      </Card>
    </main>
  );
};

export default DocumentUploadPage;