import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { ShieldAlert, CheckCircle2 } from 'lucide-react';
import { api, getApiErrorMessage } from '../../services/api';
import { useToast } from '../../context/ToastContext';
import { Button, Card } from '../../components/ui';

export const SignupPage: React.FC = () => {
  const { addToast } = useToast();
  const navigate = useNavigate();

  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [organizationName, setOrganizationName] = useState('');
  const [role, setRole] = useState<'research_analyst' | 'researcher' | 'team_manager'>('researcher');
  const [termsAccepted, setTermsAccepted] = useState(false);

  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [signupDone, setSignupDone] = useState<{
    email: string;
    devToken?: string | null;
  } | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);

    if (password !== confirmPassword) {
      setError('Password and confirm password must match.');
      return;
    }
    if (!termsAccepted) {
      setError('You must accept the Terms and Conditions to register.');
      return;
    }

    setSubmitting(true);
    try {
      const resp = await api.post('/auth/signup', {
        full_name: fullName,
        email,
        password,
        confirm_password: confirmPassword,
        organization_name: organizationName || null,
        role,
        terms_accepted: termsAccepted,
      });
      setSignupDone({
        email: resp.data.user.email,
        devToken: resp.data.dev_verification_token,
      });
      addToast({
        type: 'success',
        title: 'Account created',
        message: 'Verify your email address to complete activation.',
      });
    } catch (err) {
      setError(getApiErrorMessage(err, 'Registration failed.'));
    } finally {
      setSubmitting(false);
    }
  };

  if (signupDone) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#F8FAFC] p-4">
        <Card className="w-full max-w-md p-8 text-center">
          <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-[#ECFDF5] text-[#16A34A]">
            <CheckCircle2 className="h-6 w-6" />
          </div>
          <h2 className="mt-4 text-xl font-bold text-slate-900">Verify Your Email</h2>
          <p className="mt-2 text-sm text-slate-600">
            Account created for <span className="font-semibold">{signupDone.email}</span>.
          </p>
          {signupDone.devToken ? (
            <div className="mt-4 rounded-xl border border-emerald-200 bg-[#ECFDF5] p-4 text-left text-xs text-[#14532D]">
              <p className="font-semibold">Development Mode (SMTP Not Configured)</p>
              <p className="mt-1">
                Use the button below to verify your email right away:
              </p>
              <Button
                size="sm"
                className="mt-3 w-full"
                onClick={() =>
                  navigate(`/verify-email?token=${encodeURIComponent(signupDone.devToken || '')}`)
                }
              >
                Verify Email Now
              </Button>
            </div>
          ) : (
            <p className="mt-3 text-xs text-slate-500">
              Check your inbox for your verification link.
            </p>
          )}
          <div className="mt-6">
            <Link to="/login" className="text-sm font-semibold text-[#16A34A] hover:underline">
              Proceed to Sign In
            </Link>
          </div>
        </Card>
      </div>
    );
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-[#F8FAFC] px-4 py-10">
      <Card className="w-full max-w-lg p-8">
        <div className="mb-6">
          <Link to="/" className="inline-flex items-center gap-2 text-sm font-bold text-[#14532D]">
            <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-[#16A34A] text-white">
              R
            </span>
            ResearchIQ
          </Link>
          <h1 className="mt-4 text-2xl font-bold text-slate-900">Create your ResearchIQ account</h1>
          <p className="mt-1 text-sm text-slate-500">
            Choose your workspace role and join or create an organization.
          </p>
        </div>

        {error && (
          <div className="mb-4 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-700">
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="mb-1 block text-xs font-semibold text-slate-700">Full Name</label>
            <input
              type="text"
              required
              minLength={2}
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              placeholder="Dr. Maya Lin"
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-[#16A34A] focus:outline-none focus:ring-2 focus:ring-emerald-500/20"
            />
          </div>

          <div>
            <label className="mb-1 block text-xs font-semibold text-slate-700">Work Email</label>
            <input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="maya@acme-research.org"
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-[#16A34A] focus:outline-none focus:ring-2 focus:ring-emerald-500/20"
            />
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">Password</label>
              <input
                type="password"
                required
                minLength={8}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Min 8 chars, upper+lower+digit"
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-[#16A34A] focus:outline-none focus:ring-2 focus:ring-emerald-500/20"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">
                Confirm Password
              </label>
              <input
                type="password"
                required
                minLength={8}
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-[#16A34A] focus:outline-none focus:ring-2 focus:ring-emerald-500/20"
              />
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">
                Organization Name (Optional)
              </label>
              <input
                type="text"
                value={organizationName}
                onChange={(e) => setOrganizationName(e.target.value)}
                placeholder="Acme Intelligence Lab"
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-[#16A34A] focus:outline-none focus:ring-2 focus:ring-emerald-500/20"
              />
            </div>

            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">Select Role</label>
              <select
                value={role}
                onChange={(e) =>
                  setRole(e.target.value as 'research_analyst' | 'researcher' | 'team_manager')
                }
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm focus:border-[#16A34A] focus:outline-none focus:ring-2 focus:ring-emerald-500/20"
              >
                <option value="research_analyst">Research Analyst</option>
                <option value="researcher">Researcher</option>
                <option value="team_manager">Team Manager</option>
                <option value="administrator" disabled>
                  Administrator (Provisioned Only)
                </option>
              </select>
            </div>
          </div>

          <div className="flex items-start gap-2 rounded-lg border border-emerald-200/80 bg-[#ECFDF5]/70 p-3 text-xs text-[#14532D]">
            <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-[#16A34A]" />
            <span>
              Public registration is restricted to Research Analyst, Researcher, and Team Manager.
              Administrator accounts require secure server-side provisioning.
            </span>
          </div>

          <label className="flex items-center gap-2.5 text-xs text-slate-600">
            <input
              type="checkbox"
              checked={termsAccepted}
              onChange={(e) => setTermsAccepted(e.target.checked)}
              className="h-4 w-4 rounded border-slate-300 text-[#16A34A] focus:ring-[#16A34A]"
            />
            <span>I agree to the ResearchIQ Enterprise Terms of Service & Security Policy.</span>
          </label>

          <Button type="submit" loading={submitting} className="w-full" size="lg">
            Create Account
          </Button>
        </form>

        <p className="mt-5 text-center text-xs text-slate-500">
          Already have an account?{' '}
          <Link to="/login" className="font-semibold text-[#16A34A] hover:underline">
            Sign in
          </Link>
        </p>
      </Card>
    </div>
  );
};
