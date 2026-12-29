/* Monitoring view page - displays Prometheus metrics and system health */
import React, { useEffect, useState } from 'react';
import { useAuth } from '../context/AuthContext';
import { useNavigate } from 'react-router-dom';
import { Card, CardContent, Typography, Button, Box, Alert, Avatar, Chip, Table, TableRow, TableCell, TableContainer, Paper, styled } from '@mui/material';
import { Refresh as RefreshIcon } from '@mui/icons-material';

const TableCellStyled = styled(TableCell)`
  padding: 12px 16px;
  border-bottom: 1px solid var(-- divider, #e0e0e0);
`;

const MonitoringViewPage: React.FC = () => {
  const { user, login, checkAuth } = useAuth();
  const navigate = useNavigate();

  useEffect(() => {
    checkAuth();
  }, []);

  if (!user.isAuthenticated) {
    return <nav style={{ padding: '20px' }}><Button variant="contained" onClick={() => navigate('/login')}>Login</Button></nav>;
  }

  const [metrics, setMetrics] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [lastUpdated, setLastUpdated] = useState<string>('Never');

  useEffect(() => {
    fetchMetrics();
    const interval = setInterval(fetchMetrics, 30000); // Refresh every 30 seconds
    return () => clearInterval(interval);
  }, [fetchMetrics]);

  const fetchMetrics = async () => {
    setLoading(true);
    setError(null);
    try {
      const response = await fetch('/api/v1/metrics', {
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
        setError('Not authorized to access metrics.');
        setLoading(false);
        return;
      }

      if (!response.ok) {
        throw new Error('Failed to fetch metrics');
      }

      const data = await response.json();
      setMetrics(data.metrics || []);
      setLastUpdated(new Date().toLocaleTimeString());
    } catch (e: any) {
      // Handle expired token
      if (e.message?.includes('Session expired') || e.message?.includes('401')) {
        localStorage.removeItem('auth_token');
        login('/login');
      } else {
        setError(e.message || 'Failed to fetch metrics');
      }
      setLastUpdated(new Date().toLocaleTimeString());
    } finally {
      setLoading(false);
    }
  };

  if (!user.isAuthenticated) {
    return <nav style={{ padding: '20px' }}><Button variant="contained" onClick={() => navigate('/login')}>Login</Button></nav>;
  }

  return (
    <main style={{ padding: '20px' }}>
      <Typography variant="h4" gutterBottom>Monitoring Dashboard</Typography>

      <Box component="div" style={{ marginBottom: '20px' }}>
        <Typography>Last updated: {lastUpdated}</Typography>
      </Box>

      {error && (
        <Alert severity="error" style={{ marginBottom: '20px' }}>
          {error}
        </Alert>
      )}

      {loading && (
        <div style={{ marginTop: '20px' }}>
          <span role="status" aria-live="polite" />
          <span style={{ marginLeft: '12px' }}>Loading...</span>
        </div>
      )}

      {!loading && metrics.length === 0 && (
        <Box textAlign="center" style={{ marginTop: '20px' }}>
          <Typography variant="body2">No metrics data available.</Typography>
        </Box>
      )}

      {!loading && metrics.length > 0 && (
        <TableContainer component={Paper}>
          <Table>
            <TableHead>
              <TableRow>
                <TableCellStyled>Metric</TableCellStyled>
                <TableCellStyled>Value</TableCellStyled>
                <TableCellStyled>Unit</TableCellStyled>
              </TableRow>
            </TableHead>
            <TableBody>
              {metrics.map((metric) => (
                <TableRow key={metric.name}>
                  <TableCellStyled component="th" scope="row">
                    <Typography variant="body2">{metric.name}</Typography>
                  </TableCellStyled>
                  <TableCellStyled>
                    <Typography variant="body1" color="primary">
                      {metric.value !== undefined ? metric.value : 'N/A'}
                    </Typography>
                  </TableCellStyled>
                  <TableCellStyled>
                    <Typography variant="body2" color="text.secondary">
                      {metric.unit || ''}
                    </Typography>
                  </TableCellStyled>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </TableContainer>
      )}

      <Button
        variant="outlined"
        style={{ marginTop: '20px' }}
        onClick={() => navigate('/')}
      >
        Refresh Metrics
      </Button>
    </main>
  );
};

export default MonitoringViewPage;