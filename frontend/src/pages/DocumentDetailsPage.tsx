/* Document details page - shows document metadata and content preview */
import React, { useEffect, useState } from 'react';
import { useAuth } from '../context/AuthContext';
import { useNavigate, useParams } from 'react-router-dom';
import { Card, CardContent, Typography, Button, Box, Alert, Avatar, Chip } from '@mui/material';
import { FileDownload as DownloadIcon } from '@mui/icons-material';

const DocumentDetailsPage: React.FC = () => {
  const { user, login, checkAuth } = useAuth();
  const navigate = useNavigate();
  const { id: docId } = useParams();

  useEffect(() => {
    checkAuth();
  }, []);

  if (!user.isAuthenticated) {
    return <nav style={{ padding: '20px' }}><Button variant="contained" onClick={() => navigate('/login')}>Login</Button></nav>;
  }

  const [document, setDocument] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetchDocumentDetails();
  }, [fetchDocumentDetails]);

  const fetchDocumentDetails = async () => {
    setLoading(true);
    setError(null);
    try {
      const response = await fetch(`/api/v1/documents/${docId}`, {
        headers: {
          'Authorization': `Bearer ${localStorage.getItem('auth_token')}`,
        },
      });

      // Handle authentication error - redirect to login
      if (response.status === 401) {
        localStorage.removeItem('auth_token');
        login('/login');
        setError('Session expired. Please login again.');
        setLoading(false);
        return;
      }

      // Handle authorization error
      if (response.status === 403) {
        setError('Not authorized to access this document.');
        setLoading(false);
        return;
      }

      if (!response.ok) {
        throw new Error('Failed to fetch document details');
      }

      const data = await response.json();
      setDocument(data.document);
    } catch (e: any) {
      // Handle expired token
      if (e.message?.includes('Session expired') || e.message?.includes('401')) {
        localStorage.removeItem('auth_token');
        login('/login');
      } else {
        setError(e.message || 'Failed to fetch document details');
      }
    } finally {
      setLoading(false);
    }
  };

  if (!user.isAuthenticated) {
    return <nav style={{ padding: '20px' }}><Button variant="contained" onClick={() => navigate('/login')}>Login</Button></nav>;
  }

  if (!document) {
    return (
      <main style={{ padding: '20px' }}>
        <Typography variant="h4" gutterBottom>Document Details</Typography>
        <Alert severity="info">Document not found or still processing.</Alert>
        <Button variant="outlined" onClick={() => navigate('/documents')}>Back to Library</Button>
      </main>
    );
  }

  return (
    <main style={{ padding: '20px' }}>
      <Typography variant="h4" gutterBottom>Document Details</Typography>

      {error && (
        <Alert severity="error" style={{ marginBottom: '20px' }}>
          {error}
        </Alert>
      )}

      <Card style={{ maxWidth: '600px', marginBottom: '20px' }}>
        <CardContent>
          <Box component="div" sx={{ mb: 2 }}>
            <Typography variant="h5" component="span">
              {document.original_filename}
            </Typography>
          </Box>

          <Box component="div" sx={{ mb: 2, color: 'text.secondary' }}>
            <Typography>Type: {document.file_type.toUpperCase()}</Typography>
            <Typography>Pages: {document.page_count || 'N/A'}</Typography>
            <Typography>Size: {(document.file_size / 1024).toFixed(1)} KB</Typography>
            <Typography>Uploaded: {new Date(document.created_at).toLocaleDateString()}</Typography>
          </Box>

          {document.status === 'Completed' && (
            <Box component="div" sx={{ mt: 2 }}>
              <Typography variant="body1" component="span">
                Status: <Chip label={document.status.toUpperCase()} color="primary" size="small" />
              </Typography>
            </Box>
          )}

          {document.status === 'Failed' && (
            <Alert severity="error" style={{ mt: 2 }}>
              Document processing failed. Please try uploading again.
            </Alert>
          )}

          {document.status === 'Completed' && (
            <Box style={{ mt: 2, textAlign: 'right' }}>
              <Button
                variant="outlined"
                onClick={() => window.open(`/download/${document.id}`, '_blank')}
              >
                <DownloadIcon /> Download
              </Button>
            </Box>
          )}
        </CardContent>
      </Card>

      <Button
        variant="outlined"
        style={{ marginTop: '20px' }}
        onClick={() => navigate('/documents')}
      >
        Back to Library
      </Button>
    </main>
  );
};

export default DocumentDetailsPage;