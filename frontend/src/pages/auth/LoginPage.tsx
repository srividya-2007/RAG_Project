import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';
import { useToast } from '../../context/ToastContext';
import { getApiErrorMessage } from '../../services/api';
import { Button, Card } from '../../components/ui';
import { getDashboardRouteForRole } from '../../routes/ProtectedRoute';

export const LoginPage: React.FC = () => {
  const { login } = useAuth();
  const { addToast } = useToast();
  const navigate = useNavigate();

  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const user = await login(email, password);
      addToast({ type: 'success', title: `Welcome back, ${user.full_name}` });
      navigate(getDashboardRouteForRole(user.primary_role), { replace: true });
    } catch (err) {
      setError(getApiErrorMessage(err, 'Invalid credentials.'));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-[#F8FAFC] px-4 py-10">
      <Card className="w-full max-w-md p-8">
        <div className="mb-6">
          <Link to="/" className="inline-flex items-center gap-2 text-sm font-bold text-[#14532D]">
            <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-[#16A34A] text-white">
              R
            </span>
            ResearchIQ
          </Link>
          <h1 className="mt-4 text-2xl font-bold text-slate-900">Sign in to ResearchIQ</h1>
          <p className="mt-1 text-sm text-slate-500">
            Access your role-based intelligence workspace.
          </p>
        </div>

        {error && (
          <div className="mb-4 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-700">
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="mb-1 block text-xs font-semibold text-slate-700">Email Address</label>
            <input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@organization.org"
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-[#16A34A] focus:outline-none focus:ring-2 focus:ring-emerald-500/20"
            />
          </div>

          <div>
            <div className="mb-1 flex items-center justify-between">
              <label className="text-xs font-semibold text-slate-700">Password</label>
              <Link
                to="/forgot-password"
                className="text-xs font-medium text-[#16A34A] hover:underline"
              >
                Forgot password?
              </Link>
            </div>
            <input
              type="password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-[#16A34A] focus:outline-none focus:ring-2 focus:ring-emerald-500/20"
            />
          </div>

          <Button type="submit" loading={loading} className="w-full" size="lg">
            Sign In
          </Button>
        </form>

        <p className="mt-5 text-center text-xs text-slate-500">
          New to ResearchIQ?{' '}
          <Link to="/signup" className="font-semibold text-[#16A34A] hover:underline">
            Create an account
          </Link>
        </p>
      </Card>
    </div>
  );
};
