import React, { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { CheckCircle2, XCircle } from 'lucide-react';
import { api, getApiErrorMessage } from '../../services/api';
import { Button, Card } from '../../components/ui';

export const VerifyEmailPage: React.FC = () => {
  const [params] = useSearchParams();
  const initialToken = params.get('token') || '';
  const [token, setToken] = useState(initialToken);
  const [status, setStatus] = useState<'idle' | 'verifying' | 'success' | 'error'>('idle');
  const [message, setMessage] = useState('');

  const verify = async (tok: string) => {
    if (!tok) return;
    setStatus('verifying');
    try {
      const res = await api.post('/auth/verify-email', { token: tok });
      setStatus('success');
      setMessage(res.data.message || 'Email verified successfully.');
    } catch (err) {
      setStatus('error');
      setMessage(getApiErrorMessage(err, 'Verification failed.'));
    }
  };

  useEffect(() => {
    if (initialToken) {
      verify(initialToken);
    }
  }, [initialToken]);

  return (
    <div className="flex min-h-screen items-center justify-center bg-[#F8FAFC] px-4">
      <Card className="w-full max-w-md p-8 text-center">
        {status === 'success' ? (
          <>
            <CheckCircle2 className="mx-auto h-10 w-10 text-[#16A34A]" />
            <h1 className="mt-4 text-xl font-bold text-slate-900">Email Verified</h1>
            <p className="mt-2 text-sm text-slate-600">{message}</p>
            <Link to="/login" className="mt-6 inline-block">
              <Button>Sign In Now</Button>
            </Link>
          </>
        ) : (
          <>
            {status === 'error' && <XCircle className="mx-auto h-10 w-10 text-red-600" />}
            <h1 className="mt-3 text-xl font-bold text-slate-900">Verify Your Email</h1>
            {message && <p className="mt-2 text-xs text-red-600">{message}</p>}
            <form
              onSubmit={(e) => {
                e.preventDefault();
                verify(token);
              }}
              className="mt-4 space-y-3"
            >
              <input
                type="text"
                required
                value={token}
                onChange={(e) => setToken(e.target.value)}
                placeholder="Paste verification token"
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs font-mono"
              />
              <Button type="submit" loading={status === 'verifying'} className="w-full">
                Verify Email
              </Button>
            </form>
          </>
        )}
      </Card>
    </div>
  );
};
