import React, {
  createContext,
  useContext,
  useState,
  useEffect,
  type ReactNode,
} from 'react';

type UserRole = 'admin' | 'reviewer' | 'user';

interface User {
  id: number;
  email: string;
  fullName: string | null;
  role: UserRole;
  isAuthenticated: boolean;
}

interface UserContextType {
  user: User;
  login: (email: string, password: string) => Promise<{ success: boolean; error?: string }>;
  logout: () => void;
  checkAuth: () => Promise<void>;
}

const API_BASE_URL =
  (import.meta as any).env?.VITE_API_URL ||
  'http://localhost:8000/api/v1';

const initialUser: User = {
  id: 0,
  email: '',
  fullName: null,
  role: 'user',
  isAuthenticated: false,
};

const AuthContext = createContext<UserContextType | undefined>(undefined);

export const AuthProvider = ({ children }: { children: ReactNode }) => {
  const [user, setUser] = useState<User>(initialUser);

  const logout = () => {
    localStorage.removeItem('auth_token');
    setUser(initialUser);
  };

  const checkAuth = async () => {
    const token = localStorage.getItem('auth_token');

    if (!token) {
      setUser(initialUser);
      return;
    }

    try {
      const response = await fetch(`${API_BASE_URL}/auth/me`, {
        headers: {
          Authorization: `Bearer ${token}`,
        },
      });

      if (!response.ok) {
        logout();
        return;
      }

      const data = await response.json();

      setUser({
        id: data.id,
        email: data.email,
        fullName: data.full_name ?? null,
        role: data.roles?.[0] || 'user',
        isAuthenticated: true,
      });
    } catch {
      logout();
    }
  };

  const login = async (email: string, password: string) => {
    try {
      const formData = new URLSearchParams();
      formData.append('username', email);
      formData.append('password', password);

      const response = await fetch(`${API_BASE_URL}/auth/login`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/x-www-form-urlencoded',
        },
        body: formData.toString(),
      });

      if (response.status === 401) {
        return { success: false, error: 'Incorrect email or password.' };
      }

      if (response.status === 403) {
        return { success: false, error: 'Account disabled or locked.' };
      }

      if (!response.ok) {
        return { success: false, error: 'Login failed. Please try again.' };
      }

      const data = await response.json();

      if (!data.access_token || !data.user) {
        return { success: false, error: 'Invalid authentication response.' };
      }

      localStorage.setItem('auth_token', data.access_token);

      setUser({
        id: data.user.id,
        email: data.user.email,
        fullName: data.user.full_name ?? null,
        role: data.user.roles?.[0] || 'user',
        isAuthenticated: true,
      });

      return { success: true };
    } catch {
      return {
        success: false,
        error: 'Unable to connect to the server. Check that the backend is running.',
      };
    }
  };

  useEffect(() => {
    void checkAuth();
  }, []);

  return (
    <AuthContext.Provider value={{ user, login, logout, checkAuth }}>
      {children}
    </AuthContext.Provider>
  );
};

export const useAuth = () => {
  const context = useContext(AuthContext);

  if (!context) {
    throw new Error('useAuth must be used inside AuthProvider');
  }

  return context;
};
