/* Dashboard page - main user interface after login */
import React, { useEffect } from 'react';
import { useAuth } from '../context/AuthContext';
import { useNavigate } from 'react-router-dom';
import { Card, CardContent, Typography, Button, Alert, Chip } from '@mui/material';
import { Upload as DocUploadIcon } from '@mui/icons-material';
import { LibraryBooks as LibraryIcon } from '@mui/icons-material';

const DashboardPage: React.FC = () => {
  const { user, checkAuth, login } = useAuth();
  const navigate = useNavigate();

  useEffect(() => {
    checkAuth();
  }, []);

  if (!user.isAuthenticated) {
    return <nav style={{ padding: '20px' }}><Button variant="contained" onClick={() => navigate('/login')}>Login</Button></nav>;
  }

  return (
    <main style={{ padding: '20px' }}>
      <Typography variant="h4" gutterBottom>
        Welcome, {user.fullName || user.email.split('@')[0]}
      </Typography>

      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '20px', marginTop: '20px' }}>
        <Card style={{ width: '100%' }}>
          <CardContent>
            <Typography variant="h6">Upload Document</Typography>
            <Button variant="contained" onClick={() => navigate('/documents/upload')}>
              <DocUploadIcon /> Upload
            </Button>
          </CardContent>
        </Card>

        <Card style={{ width: '100%' }}>
          <CardContent>
            <Typography variant="h6">Document Library</Typography>
            <Button variant="contained" onClick={() => navigate('/documents/library')}>
              <LibraryIcon /> Library
            </Button>
          </CardContent>
        </Card>

        <Card style={{ width: '100%' }}>
          <CardContent>
            <Typography variant="h6">Knowledge Assistant</Typography>
            <Button variant="contained" onClick={() => navigate('/knowledge')}>
              <Chip label="QA" size="small" /> Ask Questions
            </Button>
          </CardContent>
        </Card>
      </div>

      {/* Alert for processing documents */}
      {user.isAuthenticated && (
        <Alert severity="info" style={{ marginTop: '20px' }}>
          <span>Ready to process documents. Upload PDF, DOCX, TXT, or CSV files.</span>
        </Alert>
      )}
    </main>
  );
};

export default DashboardPage;