import React from 'react';
import {
  ResponsiveContainer,
  LineChart,
  Line,
  BarChart,
  Bar,
  PieChart,
  Pie,
  Cell,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
} from 'recharts';
import { Card, EmptyState, Skeleton } from '../ui';

const EMERALD_PALETTE = ['#16A34A', '#14532D', '#22C55E', '#0D9488', '#86EFAC', '#64748B'];

export const ChartCard: React.FC<{
  title: string;
  subtitle?: string;
  loading?: boolean;
  empty?: boolean;
  emptyMessage?: string;
  children: React.ReactNode;
}> = ({ title, subtitle, loading, empty, emptyMessage = 'No recorded events in selected date range.', children }) => (
  <Card className="p-5">
    <div className="mb-4">
      <h3 className="text-sm font-semibold text-slate-900">{title}</h3>
      {subtitle && <p className="text-xs text-slate-500">{subtitle}</p>}
    </div>
    {loading ? (
      <Skeleton className="h-60 w-full" />
    ) : empty ? (
      <EmptyState title="No Data Yet" description={emptyMessage} />
    ) : (
      <div className="h-64 w-full">{children}</div>
    )}
  </Card>
);

export const ActivityLineChart: React.FC<{
  data: Array<Record<string, unknown>>;
  xKey: string;
  series: Array<{ key: string; label: string; color?: string }>;
}> = ({ data, xKey, series }) => (
  <ResponsiveContainer width="100%" height="100%">
    <LineChart data={data} margin={{ top: 8, right: 16, left: -12, bottom: 0 }}>
      <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
      <XAxis dataKey={xKey} tick={{ fontSize: 11, fill: '#64748B' }} />
      <YAxis tick={{ fontSize: 11, fill: '#64748B' }} />
      <Tooltip
        contentStyle={{
          borderRadius: '0.75rem',
          border: '1px solid #E2E8F0',
          boxShadow: '0 4px 12px rgba(15,23,42,0.08)',
          fontSize: '12px',
        }}
      />
      <Legend wrapperStyle={{ fontSize: '12px' }} />
      {series.map((s, idx) => (
        <Line
          key={s.key}
          type="monotone"
          dataKey={s.key}
          name={s.label}
          stroke={s.color || EMERALD_PALETTE[idx % EMERALD_PALETTE.length]}
          strokeWidth={2.2}
          dot={{ r: 3 }}
          activeDot={{ r: 5 }}
        />
      ))}
    </LineChart>
  </ResponsiveContainer>
);

export const ComparisonBarChart: React.FC<{
  data: Array<Record<string, unknown>>;
  xKey: string;
  bars: Array<{ key: string; label: string; color?: string }>;
}> = ({ data, xKey, bars }) => (
  <ResponsiveContainer width="100%" height="100%">
    <BarChart data={data} margin={{ top: 8, right: 16, left: -12, bottom: 0 }}>
      <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
      <XAxis dataKey={xKey} tick={{ fontSize: 11, fill: '#64748B' }} />
      <YAxis tick={{ fontSize: 11, fill: '#64748B' }} />
      <Tooltip
        contentStyle={{
          borderRadius: '0.75rem',
          border: '1px solid #E2E8F0',
          fontSize: '12px',
        }}
      />
      <Legend wrapperStyle={{ fontSize: '12px' }} />
      {bars.map((b, idx) => (
        <Bar
          key={b.key}
          dataKey={b.key}
          name={b.label}
          fill={b.color || EMERALD_PALETTE[idx % EMERALD_PALETTE.length]}
          radius={[6, 6, 0, 0]}
        />
      ))}
    </BarChart>
  </ResponsiveContainer>
);

export const DistributionPieChart: React.FC<{
  data: Array<{ name: string; value: number }>;
}> = ({ data }) => (
  <ResponsiveContainer width="100%" height="100%">
    <PieChart>
      <Pie
        data={data}
        dataKey="value"
        nameKey="name"
        cx="50%"
        cy="50%"
        innerRadius={48}
        outerRadius={82}
        paddingAngle={3}
      >
        {data.map((_, idx) => (
          <Cell key={idx} fill={EMERALD_PALETTE[idx % EMERALD_PALETTE.length]} />
        ))}
      </Pie>
      <Tooltip contentStyle={{ borderRadius: '0.75rem', border: '1px solid #E2E8F0', fontSize: '12px' }} />
      <Legend wrapperStyle={{ fontSize: '12px' }} />
    </PieChart>
  </ResponsiveContainer>
);
