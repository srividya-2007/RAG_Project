import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { api, getApiErrorMessage } from '../../services/api';
import { Button, Card } from '../../components/ui';

export const ForgotPasswordPage: React.FC = () => {
  const navigate = useNavigate();
  const [email, setEmail] = useState('');
  const [loading, setLoading] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [devToken, setDevToken] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      const resp = await api.post('/auth/forgot-password', { email });
      setMessage(resp.data.message);
      if (resp.data.dev_reset_token) {
        setDevToken(resp.data.dev_reset_token);
      }
    } catch (err) {
      setError(getApiErrorMessage(err));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-[#F8FAFC] px-4">
      <Card className="w-full max-w-md p-8">
        <h1 className="text-xl font-bold text-slate-900">Reset your password</h1>
        <p className="mt-1 text-xs text-slate-500">
          Enter your email address to receive a password reset token.
        </p>

        {error && (
          <div className="mt-4 rounded-lg border border-red-200 bg-red-50 p-3 text-xs text-red-700">
            {error}
          </div>
        )}
        {message && (
          <div className="mt-4 rounded-lg border border-emerald-200 bg-[#ECFDF5] p-3 text-xs text-[#14532D]">
            <p>{message}</p>
            {devToken && (
              <Button
                size="sm"
                className="mt-3 w-full"
                onClick={() => navigate(`/reset-password?token=${encodeURIComponent(devToken)}`)}
              >
                Continue with Development Reset Token
              </Button>
            )}
          </div>
        )}

        <form onSubmit={handleSubmit} className="mt-5 space-y-4">
          <input
            type="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="you@organization.org"
            className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-[#16A34A] focus:outline-none"
          />
          <Button type="submit" loading={loading} className="w-full">
            Send Reset Instructions
          </Button>
        </form>

        <div className="mt-5 text-center text-xs">
          <Link to="/login" className="font-semibold text-[#16A34A] hover:underline">
            Back to Sign In
          </Link>
        </div>
      </Card>
    </div>
  );
};
