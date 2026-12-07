import React from 'react';
import { Link } from 'react-router-dom';
import { Button, Card } from '../components/ui';

export const NotFoundPage: React.FC = () => (
  <div className="flex min-h-screen items-center justify-center bg-[#F8FAFC] p-4">
    <Card className="w-full max-w-md p-8 text-center">
      <p className="text-4xl font-bold text-[#16A34A]">404</p>
      <h1 className="mt-2 text-xl font-bold text-slate-900">Page Not Found</h1>
      <p className="mt-1 text-sm text-slate-500">
        The requested ResearchIQ workspace route does not exist.
      </p>
      <Link to="/" className="mt-6 inline-block">
        <Button>Go Home</Button>
      </Link>
    </Card>
  </div>
);
