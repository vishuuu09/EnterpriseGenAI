/* Approval dashboard page - lists pending approval requests */
import React, { useEffect, useState } from 'react';
import { useAuth } from '../context/AuthContext';
import { useNavigate } from 'react-router-dom';
import { Card, CardContent, Typography, Button, Box, Alert, Chip, Table, TableRow, TableCell, TableContainer, Paper } from '@mui/material';
import { CheckCircle as ApproveIcon, Warning as RejectIcon } from '@mui/icons-material';

const ApprovalDashboardPage: React.FC = () => {
  const { user, login, checkAuth } = useAuth();
  const navigate = useNavigate();

  useEffect(() => {
    checkAuth();
  }, []);

  if (!user.isAuthenticated) {
    return <nav style={{ padding: '20px' }}><Button variant="contained" onClick={() => navigate('/login')}>Login</Button></nav>;
  }

  const [approvals, setApprovals] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetchPendingApprovals();
  }, [fetchPendingApprovals]);

  const fetchPendingApprovals = async () => {
    setLoading(true);
    setError(null);
    try {
      const response = await fetch('/api/v1/approvals/pending', {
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
        setError('Not authorized to view pending approvals.');
        setLoading(false);
        return;
      }

      if (!response.ok) {
        throw new Error('Failed to fetch pending approvals');
      }

      const data = await response.json();
      setApprovals(data.approvals || []);
    } catch (e: any) {
      // Handle expired token
      if (e.message?.includes('Session expired') || e.message?.includes('401')) {
        localStorage.removeItem('auth_token');
        login('/login');
      } else {
        setError(e.message || 'Failed to fetch pending approvals');
      }
    } finally {
      setLoading(false);
    }
  };

  if (!user.isAuthenticated) {
    return <nav style={{ padding: '20px' }}><Button variant="contained" onClick={() => navigate('/login')}>Login</Button></nav>;
  }

  return (
    <main style={{ padding: '20px' }}>
      <Typography variant="h4" gutterBottom>Approval Dashboard</Typography>

      {error && (
        <Alert severity="error" style={{ marginBottom: '20px' }}>
          {error}
        </Alert>
      )}

      <Box component="div" style={{ marginBottom: '20px' }}>
        <Typography variant="body2" color="text.secondary">
          Pending approval requests: {approvals.length}
        </Typography>
      </Box>

      {loading && (
        <div style={{ marginTop: '20px' }}>
          <span role="status" aria-live="polite" />
          <span style={{ marginLeft: '12px' }}>Loading...</span>
        </div>
      )}

      {!loading && approvals.length === 0 && (
        <Box textAlign="center" style={{ marginTop: '20px' }}>
          <Typography variant="body2">No pending approval requests.</Typography>
        </Box>
      )}

      {!loading && approvals.length > 0 && (
        <TableContainer component={Paper}>
          <Table>
            <TableHead>
              <TableRow>
                <TableCell>Document</TableCell>
                <TableCell>Action Required</TableCell>
                <TableCell>Submitted</TableCell>
                <TableCell>Expires</TableCell>
                <TableCell actions>Actions</TableCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {approvals.map((approval) => (
                <TableRow key={approval.id}>
                  <TableCell component="th" scope="row">
                    <Avatar>
                      {approval.document_name?.substring(0, 2).toUpperCase()}
                    </Avatar>
                    <Typography style={{ ml: '8px' }} component="span">
                      {approval.document_name || 'Unknown Document'}
                    </Typography>
                  </TableCell>
                  <TableCell>
                    <Chip
                      label={approval.action_required.toUpperCase()}
                      size="small"
                      color={getActionColor(approval.action_required)}
                    />
                  </TableCell>
                  <TableCell>{new Date(approval.created_at).toLocaleDateString()}</TableCell>
                  <TableCell>
                    {approval.expires_at &&
                      new Date(approval.expires_at) < new Date() &&
                      <span style={{ color: 'error' }}>Expired</span>}
                    {approval.expires_at && new Date(approval.expires_at) >= new Date() &&
                      new Date(approval.expires_at).toLocaleDateString()}
                    {approval.expires_at == null && 'N/A'}
                  </TableCell>
                  <TableCell>
                    <Button
                      variant="text"
                      size="small"
                      onClick={() => approveRequest(approval.id)}
                      style={{ color: 'primary' }}
                    >
                      <ApproveIcon fontSize="small" style={{ marginRight: '4px' }} /> Approve
                    </Button>
                    <Button
                      variant="text"
                      size="small"
                      onClick={() => rejectRequest(approval.id)}
                      style={{ color: 'error' }}
                      marginLeft="8px"
                    >
                      <RejectIcon fontSize="small" style={{ marginRight: '4px' }} /> Reject
                    </Button>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </TableContainer>
      )}
    </main>
  );
};

const getActionColor = (action: string): 'primary' | 'secondary' | 'error' | 'info' => {
  const actionMap: Record<string, 'primary' | 'secondary' | 'error' | 'info'> = {
    'Approve': 'primary',
    'Reject': 'error',
    'Review': 'secondary',
    'Publish': 'info',
  };
  return actionMap[action] || 'secondary';
};

const approveRequest = async (approvalId: string) => {
  try {
    const response = await fetch(`/api/v1/approvals/${approvalId}/approve`, {
      method: 'POST',
      headers: {
        'Authorization': `Bearer ${localStorage.getItem('auth_token')}`,
      },
    });

    // Handle authentication error - redirect to login
    if (response.status === 401) {
      localStorage.removeItem('auth_token');
      login('/login');
      return;
    }

    // Handle authorization error
    if (response.status === 403) {
      alert('Not authorized to approve this request.');
      return;
    }

    if (!response.ok) {
      const errorData = await response.json();
      throw new Error(errorData.detail || 'Failed to approve');
    }

    // Success - reload the page to show updated approval status
    window.location.reload();
  } catch (e: any) {
    // Handle expired token
    if (e.message?.includes('Session expired') || e.message?.includes('401')) {
      localStorage.removeItem('auth_token');
      login('/login');
    } else {
      alert('Failed to approve: ' + (e.message || 'Unknown error'));
    }
  }
};

const rejectRequest = async (approvalId: string) => {
  try {
    const response = await fetch(`/api/v1/approvals/${approvalId}/reject`, {
      method: 'POST',
      headers: {
        'Authorization': `Bearer ${localStorage.getItem('auth_token')}`,
      },
    });

    // Handle authentication error - redirect to login
    if (response.status === 401) {
      localStorage.removeItem('auth_token');
      login('/login');
      return;
    }

    // Handle authorization error
    if (response.status === 403) {
      alert('Not authorized to reject this request.');
      return;
    }

    if (!response.ok) {
      const errorData = await response.json();
      throw new Error(errorData.detail || 'Failed to reject');
    }

    // Success - reload the page to show updated approval status
    window.location.reload();
  } catch (e: any) {
    // Handle expired token
    if (e.message?.includes('Session expired') || e.message?.includes('401')) {
      localStorage.removeItem('auth_token');
      login('/login');
    } else {
      alert('Failed to reject: ' + (e.message || 'Unknown error'));
    }
  }
};

export default ApprovalDashboardPage;