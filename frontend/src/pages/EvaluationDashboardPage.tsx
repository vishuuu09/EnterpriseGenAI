
import React, { useCallback, useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Alert,
  Box,
  Button,
  Card,
  CardContent,
  Chip,
  CircularProgress,
  Divider,
  Paper,
  Stack,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  Typography,
} from '@mui/material';
import {
  Refresh as RefreshIcon,
  Visibility as VisibilityIcon,
  ArrowBack as ArrowBackIcon,
} from '@mui/icons-material';

const API_BASE_URL =
  (import.meta as any).env?.VITE_API_URL ||
  'http://localhost:8000/api/v1';

// Evaluation creation state
interface EvaluationCreateForm {
  name: string;
  description: string;
  questions: string[];
  groundTruth: Record<string, { reference_answer: string; relevant_chunk_ids: number[] }>;
}

interface Evaluation {
  id: number;
  name: string;
  description: string | null;
  status: string;
  questions_count: number | null;
  created_at: string | null;
  completed_at: string | null;
}

interface EvaluationHistoryResponse {
  total: number;
  skip: number;
  limit: number;
  items: Evaluation[];
}

interface EvaluationDetail extends Evaluation {
  results: Record<string, unknown>;
}

const PAGE_SIZE = 10;

const formatDate = (value: string | null) => {
  if (!value) return 'Not available';

  const date = new Date(value);

  if (Number.isNaN(date.getTime())) return 'Invalid date';

  return date.toLocaleString();
};

const EvaluationDashboardPage: React.FC = () => {
  const navigate = useNavigate();

  const [evaluations, setEvaluations] = useState<Evaluation[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [selectedEvaluation, setSelectedEvaluation] =
    useState<EvaluationDetail | null>(null);

  const [detailLoading, setDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState<string | null>(null);

  // Create evaluation form state
  const [creatingEvaluation, setCreatingEvaluation] = useState(false);
  const [createError, setCreateError] = useState<string | null>(null);
  const [formValues, setFormValues] = useState<EvaluationCreateForm>({
    name: '',
    description: '',
    questions: [],
    groundTruth: {},
  });

  const fetchHistory = useCallback(async () => {
    const token = localStorage.getItem('auth_token');

    if (!token) {
      navigate('/login');
      return;
    }

    setLoading(true);
    setError(null);

    try {
      const skip = page * PAGE_SIZE;

      const response = await fetch(
        `${API_BASE_URL}/evaluation/history?skip=${skip}&limit=${PAGE_SIZE}`,
        {
          headers: {
            Authorization: `Bearer ${token}`,
          },
        }
      );

      if (response.status === 401) {
        localStorage.removeItem('auth_token');
        navigate('/login');
        return;
      }

      if (response.status === 403) {
        throw new Error('You are not authorized to view evaluation history.');
      }

      if (!response.ok) {
        throw new Error(`Unable to load evaluation history (${response.status}).`);
      }

      const data: EvaluationHistoryResponse = await response.json();

      setEvaluations(data.items ?? []);
      setTotal(data.total ?? 0);
    } catch (err: unknown) {
      setError(
        err instanceof Error
          ? err.message
          : 'An unexpected error occurred while loading history.'
      );
    } finally {
      setLoading(false);
    }
  }, [page, navigate]);

  useEffect(() => {
    void fetchHistory();
  }, [fetchHistory]);

  const openEvaluation = async (evaluationId: number) => {
    const token = localStorage.getItem('auth_token');

    if (!token) {
      navigate('/login');
      return;
    }

    setDetailLoading(true);
    setDetailError(null);
    setSelectedEvaluation(null);

    try {
      const response = await fetch(
        `${API_BASE_URL}/evaluation/history/${evaluationId}`,
        {
          headers: {
            Authorization: `Bearer ${token}`,
          },
        }
      );

      if (response.status === 401) {
        localStorage.removeItem('auth_token');
        navigate('/login');
        return;
      }

      if (response.status === 404) {
        throw new Error('Evaluation not found or access denied.');
      }

      if (!response.ok) {
        throw new Error(`Unable to load evaluation details (${response.status}).`);
      }

      const data: EvaluationDetail = await response.json();
      setSelectedEvaluation(data);
    } catch (err: unknown) {
      setDetailError(
        err instanceof Error
          ? err.message
          : 'Unable to load evaluation details.'
      );
    } finally {
      setDetailLoading(false);
    }
  };

  const createEvaluation = async () => {
    const token = localStorage.getItem('auth_token');

    if (!token) {
      navigate('/login');
      return;
    }

    setCreateError(null);
    setCreatingEvaluation(true);

    try {
      const formData = formValues;

      const response = await fetch(
        `${API_BASE_URL}/evaluation/create`,
        {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            Authorization: `Bearer ${token}`,
          },
          body: JSON.stringify({
            name: formData.name,
            description: formData.description,
            questions: formData.questions,
            ground_truth: formData.groundTruth,
          }),
        }
      );

      if (response.status === 401) {
        localStorage.removeItem('auth_token');
        navigate('/login');
        return;
      }

      if (response.status === 403) {
        throw new Error('You are not authorized to create evaluations.');
      }

      if (!response.ok) {
        const errorData = await response.json();
        throw new Error(
          errorData.detail || `Unable to create evaluation (${response.status}).`
        );
      }

      const data = await response.json();
      setCreatingEvaluation(false);

      // Refresh history after successful creation
      void fetchHistory();

      // Optionally open the newly created evaluation
      if (data.evaluation_id) {
        void openEvaluation(data.evaluation_id);
      }

      // Reset form
      setFormValues({
        name: '',
        description: '',
        questions: [],
        groundTruth: {},
      });
    } catch (err: unknown) {
      setCreateError(
        err instanceof Error
          ? err.message
          : 'Unable to create evaluation.'
      );
      setCreatingEvaluation(false);
    }
  };

  const getStatusColor = (
    status: string
  ): 'success' | 'warning' | 'error' | 'default' => {
    switch (status.toLowerCase()) {
      case 'completed':
      case 'success':
        return 'success';
      case 'pending':
      case 'running':
        return 'warning';
      case 'failed':
      case 'error':
        return 'error';
      default:
        return 'default';
    }
  };

  const renderResults = (results: Record<string, unknown>) => {
    if (!results || Object.keys(results).length === 0) {
      return (
        <Typography color="text.secondary">
          No detailed results have been stored for this evaluation.
        </Typography>
      );
    }

    return (
      <Box
        component="pre"
        sx={{
          backgroundColor: 'grey.100',
          color: 'text.primary',
          padding: 2,
          borderRadius: 1,
          overflowX: 'auto',
          fontSize: 13,
          whiteSpace: 'pre-wrap',
          overflowWrap: 'anywhere',
        }}
      >
        {JSON.stringify(results, null, 2)}
      </Box>
    );
  };

  return (
    <Box sx={{ p: { xs: 2, md: 4 }, maxWidth: 1200, mx: 'auto' }}>
      <Stack
        direction={{ xs: 'column', sm: 'row' }}
        justifyContent="space-between"
        alignItems={{ xs: 'flex-start', sm: 'center' }}
        spacing={2}
        sx={{ mb: 3 }}
      >
        <Box>
          <Typography variant="h4" fontWeight={700}>
            Evaluation Dashboard
          </Typography>
          <Typography color="text.secondary" sx={{ mt: 0.5 }}>
            Review previous evaluations and inspect their results.
          </Typography>
        </Box>

        <Button
          variant="outlined"
          startIcon={<RefreshIcon />}
          onClick={() => void fetchHistory()}
          disabled={loading}
        >
          Refresh
        </Button>
      </Stack>

      {error && (
        <Alert severity="error" sx={{ mb: 3 }}>
          {error}
        </Alert>
      )}

      {creatingEvaluation && (
        <Alert severity="info" sx={{ mb: 3 }}>
          Creating evaluation...
        </Alert>
      )}

      {/* Create Evaluation Form */}
      {(!selectedEvaluation || detailLoading) && (
        <Card sx={{ mb: 3 }}>
          <CardContent>
            <Typography variant="h6" fontWeight={700} sx={{ mb: 2 }}>
              Create New Evaluation
            </Typography>

            <Box sx={{ mb: 1 }}>
              <Typography color="text.secondary">Evaluation Name</Typography>
              <TextField
                sx={{ mb: 1 }}
                variant="outlined"
                fullWidth
                value={formValues.name}
                onChange={(e) =>
                  setFormValues({
                    ...formValues,
                    name: e.target.value,
                  })
                }
                placeholder="Enter evaluation name"
              />
            </Box>

            <Box sx={{ mb: 1 }}>
              <Typography color="text.secondary">Description</Typography>
              <TextField
                sx={{ mb: 1 }}
                variant="outlined"
                fullWidth
                multiline
                rows={3}
                value={formValues.description}
                onChange={(e) =>
                  setFormValues({
                    ...formValues,
                    description: e.target.value,
                  })
                }
                placeholder="Enter evaluation description (optional)"
              />
            </Box>

            <Box sx={{ mb: 1 }}>
              <Typography color="text.secondary">Evaluation Questions</Typography>
              <TextField
                sx={{ mb: 1 }}
                variant="outlined"
                fullWidth
                multiline
                rows={4}
                value={formValues.questions.join('\n')}
                onChange={(e) => {
                  const questions = e.target.value
                    .split('\n')
                    .filter((q: string) => q.trim())
                    .map((q: string) => q.trim());
                  setFormValues({
                    ...formValues,
                    questions,
                  });
                }}
                placeholder="Enter one question per line (optional - will use default dataset if empty)"
              />
            </Box>

            <Box sx={{ mb: 2 }}>
              <Typography color="text.secondary">
                Ground Truth Answers (one per question)
              </Typography>
              {formValues.questions.map((question, idx) => (
                <Box key={idx} sx={{ mb: 1 }}>
                  <Typography variant="caption">
                    {question}
                  </Typography>
                  <TextField
                    sx={{ mb: 1, width: 0.5 }}
                    variant="outlined"
                    fullWidth
                    value={
                      formValues.groundTruth[question]
                        ?.reference_answer ?? ''
                    }
                    onChange={(e) =>
                      setFormValues({
                        ...formValues,
                        groundTruth: {
                          ...formValues.groundTruth,
                          [question]: {
                            reference_answer: e.target.value,
                            relevant_chunk_ids: formValues.groundTruth[question]
                              ?.relevant_chunk_ids ?? [],
                          },
                        },
                      })
                    }
                    placeholder="Enter reference answer (optional)"
                  />
                  <Typography color="text.secondary" variant="caption">
                    Relevant chunk IDs (comma-separated):{' '}
                    {formValues.groundTruth[question]?.relevant_chunk_ids?.join(
                      ', '
                    ) ?? ''}
                  </Typography>
                </Box>
              ))}
            </Box>

            <Button
              variant="contained"
              sx={{ mt: 1 }}
              disabled={formValues.questions.length === 0 && Object.keys(formValues.groundTruth).length === 0}
              onClick={createEvaluation}
            >
              {creatingEvaluation ? 'Creating...' : 'Create Evaluation'}
            </Button>
          </CardContent>
        </Card>
      )}

      {createError && (
        <Alert severity="error" sx={{ mb: 3 }}>
          {createError}
        </Alert>
      )}

      <Stack direction={{ xs: 'column', sm: 'row' }} spacing={2} sx={{ mb: 3 }}>
        <Card sx={{ flex: 1 }}>
          <CardContent>
            <Typography color="text.secondary" variant="body2">
              Total evaluations
            </Typography>
            <Typography variant="h4" fontWeight={700}>
              {total}
            </Typography>
          </CardContent>
        </Card>

        <Card sx={{ flex: 1 }}>
          <CardContent>
            <Typography color="text.secondary" variant="body2">
              Records on this page
            </Typography>
            <Typography variant="h4" fontWeight={700}>
              {evaluations.length}
            </Typography>
          </CardContent>
        </Card>
      </Stack>

      {selectedEvaluation && (
        <Card sx={{ mb: 3 }}>
          <CardContent>
            <Stack
              direction="row"
              justifyContent="space-between"
              alignItems="center"
              spacing={2}
            >
              <Typography variant="h6" fontWeight={700}>
                Evaluation Details
              </Typography>

              <Button
                startIcon={<ArrowBackIcon />}
                onClick={() => setSelectedEvaluation(null)}
              >
                Back to history
              </Button>
            </Stack>

            <Divider sx={{ my: 2 }} />

            <Typography variant="h6">
              {selectedEvaluation.name}
            </Typography>

            <Typography color="text.secondary" sx={{ mt: 1 }}>
              {selectedEvaluation.description || 'No description provided.'}
            </Typography>

            <Stack
              direction={{ xs: 'column', sm: 'row' }}
              spacing={2}
              sx={{ mt: 2, mb: 3 }}
            >
              <Box>
                <Typography variant="caption" color="text.secondary">
                  Status
                </Typography>
                <Box>
                  <Chip
                    label={selectedEvaluation.status}
                    color={getStatusColor(selectedEvaluation.status)}
                    size="small"
                  />
                </Box>
              </Box>

              <Box>
                <Typography variant="caption" color="text.secondary">
                  Questions
                </Typography>
                <Typography>
                  {selectedEvaluation.questions_count ?? 0}
                </Typography>
              </Box>

              <Box>
                <Typography variant="caption" color="text.secondary">
                  Created
                </Typography>
                <Typography>
                  {formatDate(selectedEvaluation.created_at)}
                </Typography>
              </Box>

              <Box>
                <Typography variant="caption" color="text.secondary">
                  Completed
                </Typography>
                <Typography>
                  {formatDate(selectedEvaluation.completed_at)}
                </Typography>
              </Box>
            </Stack>

            <Typography variant="subtitle1" fontWeight={700} sx={{ mb: 1 }}>
              Stored Evaluation Results
            </Typography>

            {renderResults(selectedEvaluation.results)}
          </CardContent>
        </Card>
      )}

      {detailLoading && (
        <Box sx={{ display: 'flex', justifyContent: 'center', p: 3 }}>
          <CircularProgress />
        </Box>
      )}

      {detailError && (
        <Alert severity="error" sx={{ mb: 2 }}>
          {detailError}
        </Alert>
      )}

      {!selectedEvaluation && !detailLoading && (
        <Card>
          <CardContent>
            <Typography variant="h6" fontWeight={700} sx={{ mb: 2 }}>
              Evaluation History
            </Typography>

            {loading ? (
              <Box sx={{ display: 'flex', justifyContent: 'center', p: 5 }}>
                <CircularProgress />
              </Box>
            ) : evaluations.length === 0 ? (
              <Box sx={{ textAlign: 'center', py: 5 }}>
                <Typography variant="h6">
                  No evaluation history found
                </Typography>
                <Typography color="text.secondary" sx={{ mt: 1 }}>
                  Evaluation records will appear here when they are created.
                </Typography>
              </Box>
            ) : (
              <>
                <TableContainer component={Paper} variant="outlined">
                  <Table>
                    <TableHead>
                      <TableRow>
                        <TableCell><strong>Name</strong></TableCell>
                        <TableCell><strong>Status</strong></TableCell>
                        <TableCell><strong>Questions</strong></TableCell>
                        <TableCell><strong>Created</strong></TableCell>
                        <TableCell align="right"><strong>Action</strong></TableCell>
                      </TableRow>
                    </TableHead>

                    <TableBody>
                      {evaluations.map((evaluation) => (
                        <TableRow key={evaluation.id} hover>
                          <TableCell>
                            <Typography fontWeight={600}>
                              {evaluation.name}
                            </Typography>
                            <Typography variant="caption" color="text.secondary">
                              ID: {evaluation.id}
                            </Typography>
                          </TableCell>

                          <TableCell>
                            <Chip
                              label={evaluation.status}
                              color={getStatusColor(evaluation.status)}
                              size="small"
                            />
                          </TableCell>

                          <TableCell>
                            {evaluation.questions_count ?? 0}
                          </TableCell>

                          <TableCell>
                            {formatDate(evaluation.created_at)}
                          </TableCell>

                          <TableCell align="right">
                            <Button
                              size="small"
                              startIcon={<VisibilityIcon />}
                              onClick={() => void openEvaluation(evaluation.id)}
                            >
                              View
                            </Button>
                          </TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                </TableContainer>

                <Stack
                  direction="row"
                  justifyContent="space-between"
                  alignItems="center"
                  sx={{ mt: 2 }}
                >
                  <Typography variant="body2" color="text.secondary">
                    Showing {page * PAGE_SIZE + 1}–
                    {Math.min((page + 1) * PAGE_SIZE, total)} of {total}
                  </Typography>

                  <Stack direction="row" spacing={1}>
                    <Button
                      variant="outlined"
                      disabled={page === 0 || loading}
                      onClick={() => setPage((current) => current - 1)}
                    >
                      Previous
                    </Button>

                    <Button
                      variant="outlined"
                      disabled={(page + 1) * PAGE_SIZE >= total || loading}
                      onClick={() => setPage((current) => current + 1)}
                    >
                      Next
                    </Button>
                  </Stack>
                </Stack>
              </>
            )}
          </CardContent>
        </Card>
      )}
    </Box>
  );
};

export default EvaluationDashboardPage;
