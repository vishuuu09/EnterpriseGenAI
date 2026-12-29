import React, { useState, type FormEvent } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';

const LoginPage: React.FC = () => {
  const navigate = useNavigate();
  const auth = useAuth();

  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setError('');

    if (!email.trim() || !password) {
      setError('Please enter your email and password.');
      return;
    }

    setLoading(true);

    try {
      const result = await auth.login(email.trim(), password);

      if (result.success) {
        navigate('/', { replace: true });
      } else {
        setError(result.error || 'Unable to sign in. Please try again.');
      }
    } finally {
      setLoading(false);
    }
  };

  return (
    <main style={styles.page}>
      <section style={styles.card}>
        <div style={styles.logo}>
          <span style={styles.logoIcon}>E</span>
          <span style={styles.brand}>EnterpriseGenAI</span>
        </div>

        <div style={styles.heading}>
          <h1 style={styles.title}>Welcome back</h1>
          <p style={styles.subtitle}>
            Sign in to access your enterprise intelligence workspace.
          </p>
        </div>

        <form onSubmit={handleSubmit} style={styles.form}>
          <label htmlFor="email" style={styles.label}>Email address</label>
          <input
            id="email"
            type="email"
            autoComplete="username"
            placeholder="you@company.com"
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            style={styles.input}
            required
          />

          <div style={styles.passwordHeader}>
            <label htmlFor="password" style={styles.label}>Password</label>
          </div>

          <div style={styles.passwordWrapper}>
            <input
              id="password"
              type={showPassword ? 'text' : 'password'}
              autoComplete="current-password"
              placeholder="Enter your password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              style={styles.passwordInput}
              required
            />
            <button
              type="button"
              onClick={() => setShowPassword(!showPassword)}
              style={styles.showButton}
            >
              {showPassword ? 'Hide' : 'Show'}
            </button>
          </div>

          {error && (
            <div role="alert" style={styles.error}>
              {error}
            </div>
          )}

          <button
            type="submit"
            disabled={loading}
            style={{
              ...styles.submitButton,
              opacity: loading ? 0.7 : 1,
              cursor: loading ? 'wait' : 'pointer',
            }}
          >
            {loading ? 'Signing in...' : 'Sign in'}
          </button>
        </form>

        <p style={styles.footer}>
          Secure access to your enterprise knowledge platform.
        </p>
      </section>
    </main>
  );
};

const styles: Record<string, React.CSSProperties> = {
  page: {
    minHeight: '100vh',
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    padding: '24px',
    boxSizing: 'border-box',
    background: '#f3f6fb',
  },
  card: {
    width: '100%',
    maxWidth: '420px',
    padding: '40px',
    boxSizing: 'border-box',
    background: '#ffffff',
    border: '1px solid #e5eaf2',
    borderRadius: '16px',
    boxShadow: '0 16px 45px rgba(20, 40, 80, 0.08)',
  },
  logo: {
    display: 'flex',
    alignItems: 'center',
    gap: '11px',
    marginBottom: '38px',
  },
  logoIcon: {
    width: '38px',
    height: '38px',
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    borderRadius: '10px',
    background: '#2457d6',
    color: '#ffffff',
    fontSize: '21px',
    fontWeight: 700,
  },
  brand: {
    color: '#17233d',
    fontSize: '19px',
    fontWeight: 700,
    letterSpacing: '-0.4px',
  },
  heading: {
    marginBottom: '28px',
  },
  title: {
    margin: '0 0 9px',
    color: '#17233d',
    fontSize: '29px',
    letterSpacing: '-0.8px',
  },
  subtitle: {
    margin: 0,
    color: '#718096',
    fontSize: '14px',
    lineHeight: 1.6,
  },
  form: {
    display: 'flex',
    flexDirection: 'column',
  },
  label: {
    marginBottom: '9px',
    color: '#34415a',
    fontSize: '13px',
    fontWeight: 600,
  },
  input: {
    width: '100%',
    height: '46px',
    boxSizing: 'border-box',
    padding: '0 13px',
    marginBottom: '21px',
    border: '1px solid #dce3ed',
    borderRadius: '8px',
    outline: 'none',
    fontSize: '14px',
    background: '#ffffff',
  },
  passwordHeader: {
    display: 'flex',
  },
  passwordWrapper: {
    display: 'flex',
    alignItems: 'center',
    height: '46px',
    marginBottom: '20px',
    border: '1px solid #dce3ed',
    borderRadius: '8px',
    overflow: 'hidden',
  },
  passwordInput: {
    flex: 1,
    minWidth: 0,
    height: '100%',
    padding: '0 13px',
    border: 'none',
    outline: 'none',
    fontSize: '14px',
  },
  showButton: {
    height: '100%',
    padding: '0 13px',
    border: 'none',
    background: '#ffffff',
    color: '#2457d6',
    fontSize: '13px',
    fontWeight: 600,
    cursor: 'pointer',
  },
  error: {
    padding: '11px 12px',
    marginBottom: '17px',
    border: '1px solid #fecaca',
    borderRadius: '7px',
    background: '#fef2f2',
    color: '#b91c1c',
    fontSize: '13px',
    lineHeight: 1.5,
  },
  submitButton: {
    width: '100%',
    height: '47px',
    border: 'none',
    borderRadius: '8px',
    background: '#2457d6',
    color: '#ffffff',
    fontSize: '14px',
    fontWeight: 600,
  },
  footer: {
    margin: '27px 0 0',
    paddingTop: '19px',
    borderTop: '1px solid #edf0f5',
    color: '#8792a5',
    fontSize: '12px',
    textAlign: 'center',
  },
};

export default LoginPage;
