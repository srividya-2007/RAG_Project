import React from 'react';
import { Link } from 'react-router-dom';
import { ShieldOff } from 'lucide-react';
import { useAuth } from '../../context/AuthContext';
import { Button, Card } from '../../components/ui';
import { getDashboardRouteForRole } from '../../routes/ProtectedRoute';

export const UnauthorizedPage: React.FC = () => {
  const { user } = useAuth();
  const target = user ? getDashboardRouteForRole(user.primary_role) : '/login';

  return (
    <div className="flex min-h-screen items-center justify-center bg-[#F8FAFC] px-4">
      <Card className="w-full max-w-md p-8 text-center">
        <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-red-50 text-red-600">
          <ShieldOff className="h-6 w-6" />
        </div>
        <h1 className="mt-4 text-xl font-bold text-slate-900">Unauthorized Access</h1>
        <p className="mt-2 text-sm text-slate-600">
          Your current role does not have permission to view this resource. This access check is
          enforced by ResearchIQ RBAC policy.
        </p>
        <div className="mt-6">
          <Link to={target}>
            <Button>Return to Permitted Workspace</Button>
          </Link>
        </div>
      </Card>
    </div>
  );
};
