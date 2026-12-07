import React, { useEffect, useMemo, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import {
  Activity,
  Bell,
  Bot,
  ChevronDown,
  ChevronRight,
  FileText,
  FolderOpen,
  LayoutDashboard,
  LogOut,
  Menu,
  Search,
  Settings,
  Shield,
  Sliders,
  Users,
  X,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { useWebSocket } from '../context/WebSocketContext';
import { api } from '../services/api';
import { NotificationItem } from '../types';
import { Badge, cn } from '../components/ui';
import { getDashboardRouteForRole } from '../routes/ProtectedRoute';

interface NavItem {
  label: string;
  to: string;
  icon: React.ReactNode;
  roles?: string[];
}

export const DashboardLayout: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { user, logout } = useAuth();
  const { connected, notifications, setNotifications } = useWebSocket();
  const location = useLocation();
  const navigate = useNavigate();

  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);
  const [globalSearch, setGlobalSearch] = useState('');

  useEffect(() => {
    if (!user) return;
    api
      .get<NotificationItem[]>('/notifications')
      .then((res) => setNotifications(res.data))
      .catch(() => {});
  }, [user, setNotifications]);

  const role = user?.primary_role || 'researcher';
  const homeRoute = getDashboardRouteForRole(role);

  const navItems: NavItem[] = useMemo(() => {
    const base: NavItem[] = [
      {
        label: 'Dashboard',
        to: homeRoute,
        icon: <LayoutDashboard className="h-4 w-4" />,
      },
      {
        label: 'AI Research Workspace',
        to: '/workspace',
        icon: <Bot className="h-4 w-4" />,
      },
      {
        label: 'Document Library & RAG',
        to: '/documents',
        icon: <FolderOpen className="h-4 w-4" />,
      },
      {
        label: 'Research Reports',
        to: '/reports',
        icon: <FileText className="h-4 w-4" />,
      },
    ];

    if (role === 'team_manager' || role === 'administrator') {
      base.push({
        label: 'Team Management',
        to: '/teams',
        icon: <Users className="h-4 w-4" />,
      });
    }

    if (role === 'administrator') {
      base.push(
        {
          label: 'Security Center',
          to: '/security',
          icon: <Shield className="h-4 w-4" />,
        },
        {
          label: 'Platform Admin',
          to: '/admin',
          icon: <Activity className="h-4 w-4" />,
        }
      );
    }

    base.push({
      label: 'AI & Env Configuration',
      to: '/configuration',
      icon: <Sliders className="h-4 w-4" />,
    });

    base.push({
      label: 'Profile & Security',
      to: '/settings',
      icon: <Settings className="h-4 w-4" />,
    });

    return base;
  }, [homeRoute, role]);

  const unreadCount = notifications.filter((n) => !n.is_read).length;

  const breadcrumbs = useMemo(() => {
    const parts = location.pathname.split('/').filter(Boolean);
    return parts.map((p, idx) => ({
      label: p.replace(/[-_]/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase()),
      to: '/' + parts.slice(0, idx + 1).join('/'),
    }));
  }, [location.pathname]);

  const handleGlobalSearch = (e: React.FormEvent) => {
    e.preventDefault();
    if (!globalSearch.trim()) return;
    navigate(`/documents?q=${encodeURIComponent(globalSearch.trim())}`);
    setGlobalSearch('');
  };

  const markAllRead = async () => {
    try {
      await api.put('/notifications/read-all');
      setNotifications((prev) => prev.map((n) => ({ ...n, is_read: true })));
    } catch {
      // ignore
    }
  };

  const handleLogout = async () => {
    await logout();
    navigate('/login');
  };

  const roleDisplay: Record<string, string> = {
    research_analyst: 'Research Analyst',
    researcher: 'Researcher',
    team_manager: 'Team Manager',
    administrator: 'Administrator',
  };

  return (
    <div className="flex min-h-screen bg-[#F8FAFC] text-slate-900">
      {/* Mobile Sidebar Backdrop */}
      {sidebarOpen && (
        <div
          className="fixed inset-0 z-30 bg-slate-900/40 lg:hidden"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      {/* Left Sidebar */}
      <aside
        className={cn(
          'fixed inset-y-0 left-0 z-40 flex w-64 flex-col border-r border-slate-200 bg-white transition-transform duration-200 lg:static lg:translate-x-0',
          sidebarOpen ? 'translate-x-0' : '-translate-x-full'
        )}
      >
        <div className="flex h-16 items-center justify-between border-b border-slate-200 px-5">
          <Link to={homeRoute} className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#16A34A] text-white font-bold shadow-sm">
              R
            </div>
            <div>
              <span className="text-base font-bold tracking-tight text-[#14532D]">ResearchIQ</span>
              <p className="text-[10px] font-medium uppercase tracking-wider text-slate-400">
                Intelligence Suite
              </p>
            </div>
          </Link>
          <button
            onClick={() => setSidebarOpen(false)}
            className="rounded-lg p-1 text-slate-500 hover:bg-slate-100 lg:hidden"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="px-4 py-3">
          <div className="rounded-xl border border-emerald-100 bg-[#ECFDF5] p-3">
            <p className="text-[11px] font-medium text-[#14532D]/70">Signed-in Role</p>
            <p className="mt-0.5 text-xs font-semibold text-[#14532D]">
              {roleDisplay[role] || role}
            </p>
            {user?.organization_name && (
              <p className="mt-0.5 truncate text-[11px] text-emerald-700">
                {user.organization_name}
              </p>
            )}
          </div>
        </div>

        <nav className="flex-1 space-y-1 overflow-y-auto px-3 py-2">
          {navItems.map((item) => {
            const active =
              location.pathname === item.to ||
              (item.to !== homeRoute && location.pathname.startsWith(item.to));
            return (
              <Link
                key={item.to}
                to={item.to}
                onClick={() => setSidebarOpen(false)}
                className={cn(
                  'flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition-colors',
                  active
                    ? 'bg-[#ECFDF5] text-[#14532D] font-semibold'
                    : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'
                )}
              >
                <span className={active ? 'text-[#16A34A]' : 'text-slate-400'}>{item.icon}</span>
                {item.label}
              </Link>
            );
          })}
        </nav>

        <div className="border-t border-slate-200 p-4">
          <div className="flex items-center justify-between text-xs text-slate-500">
            <span>Live Socket</span>
            <span className="inline-flex items-center gap-1.5 font-medium">
              <span
                className={cn(
                  'h-2 w-2 rounded-full',
                  connected ? 'bg-[#16A34A]' : 'bg-slate-300'
                )}
              />
              {connected ? 'Connected' : 'Reconnecting'}
            </span>
          </div>
        </div>
      </aside>

      {/* Main Content Shell */}
      <div className="flex min-w-0 flex-1 flex-col">
        {/* Top Navbar */}
        <header className="sticky top-0 z-20 flex h-16 items-center justify-between gap-4 border-b border-slate-200 bg-white/95 px-4 backdrop-blur sm:px-6">
          <div className="flex items-center gap-3">
            <button
              onClick={() => setSidebarOpen(true)}
              className="rounded-lg p-2 text-slate-600 hover:bg-slate-100 lg:hidden"
              aria-label="Open menu"
            >
              <Menu className="h-5 w-5" />
            </button>
            <nav className="hidden items-center gap-1.5 text-xs text-slate-500 sm:flex">
              <Link to={homeRoute} className="font-medium hover:text-[#16A34A]">
                ResearchIQ
              </Link>
              {breadcrumbs.map((b) => (
                <React.Fragment key={b.to}>
                  <ChevronRight className="h-3.5 w-3.5 text-slate-300" />
                  <span className="font-medium text-slate-700">{b.label}</span>
                </React.Fragment>
              ))}
            </nav>
          </div>

          <div className="flex flex-1 items-center justify-end gap-3">
            <form onSubmit={handleGlobalSearch} className="hidden w-full max-w-xs md:block">
              <div className="relative">
                <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                <input
                  type="text"
                  value={globalSearch}
                  onChange={(e) => setGlobalSearch(e.target.value)}
                  placeholder="Semantic search documents..."
                  className="w-full rounded-lg border border-slate-200 bg-[#F8FAFC] py-1.5 pl-9 pr-3 text-sm text-slate-800 placeholder:text-slate-400 focus:border-[#16A34A] focus:bg-white focus:outline-none focus:ring-2 focus:ring-emerald-500/20"
                />
              </div>
            </form>

            {/* Notifications Dropdown */}
            <div className="relative">
              <button
                onClick={() => {
                  setNotifOpen((v) => !v);
                  setProfileOpen(false);
                }}
                className="relative rounded-lg border border-slate-200 bg-white p-2 text-slate-600 hover:bg-slate-50"
                aria-label="Notifications"
              >
                <Bell className="h-4 w-4" />
                {unreadCount > 0 && (
                  <span className="absolute -right-1 -top-1 flex h-4 min-w-[16px] items-center justify-center rounded-full bg-[#16A34A] px-1 text-[10px] font-bold text-white">
                    {unreadCount}
                  </span>
                )}
              </button>

              {notifOpen && (
                <div className="absolute right-0 mt-2 w-80 rounded-xl border border-slate-200 bg-white p-3 shadow-elevated">
                  <div className="mb-2 flex items-center justify-between border-b border-slate-100 pb-2">
                    <span className="text-xs font-semibold text-slate-900">Notifications</span>
                    <button
                      onClick={markAllRead}
                      className="text-xs font-medium text-[#16A34A] hover:underline"
                    >
                      Mark all read
                    </button>
                  </div>
                  <div className="max-h-72 space-y-2 overflow-y-auto">
                    {notifications.length === 0 ? (
                      <p className="py-6 text-center text-xs text-slate-400">
                        No notifications yet.
                      </p>
                    ) : (
                      notifications.slice(0, 12).map((n) => (
                        <div
                          key={n.id}
                          onClick={() => {
                            if (n.link) navigate(n.link);
                            setNotifOpen(false);
                          }}
                          className={cn(
                            'cursor-pointer rounded-lg border p-2.5 text-xs transition-colors',
                            n.is_read
                              ? 'border-slate-100 bg-white text-slate-600'
                              : 'border-emerald-200 bg-[#ECFDF5]/60 text-slate-900'
                          )}
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-semibold">{n.title}</span>
                            <Badge tone={n.severity === 'error' ? 'red' : n.severity === 'success' ? 'green' : 'slate'}>
                              {n.category.replace('_', ' ')}
                            </Badge>
                          </div>
                          <p className="mt-1 text-[11px] text-slate-600">{n.message}</p>
                        </div>
                      ))
                    )}
                  </div>
                </div>
              )}
            </div>

            {/* Profile Dropdown */}
            <div className="relative">
              <button
                onClick={() => {
                  setProfileOpen((v) => !v);
                  setNotifOpen(false);
                }}
                className="flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-left hover:bg-slate-50"
              >
                <div className="flex h-7 w-7 items-center justify-center rounded-full bg-[#14532D] text-xs font-semibold text-white">
                  {user?.full_name?.[0]?.toUpperCase() || 'U'}
                </div>
                <div className="hidden text-xs sm:block">
                  <p className="font-semibold text-slate-800">{user?.full_name}</p>
                  <p className="text-[11px] text-slate-500">{roleDisplay[role] || role}</p>
                </div>
                <ChevronDown className="h-3.5 w-3.5 text-slate-400" />
              </button>

              {profileOpen && (
                <div className="absolute right-0 mt-2 w-56 rounded-xl border border-slate-200 bg-white p-1.5 shadow-elevated">
                  <div className="border-b border-slate-100 px-3 py-2 text-xs">
                    <p className="font-semibold text-slate-900">{user?.full_name}</p>
                    <p className="truncate text-slate-500">{user?.email}</p>
                  </div>
                  <Link
                    to="/settings"
                    onClick={() => setProfileOpen(false)}
                    className="mt-1 flex items-center gap-2 rounded-lg px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-100"
                  >
                    <Settings className="h-3.5 w-3.5" /> Profile & Security
                  </Link>
                  <Link
                    to="/configuration"
                    onClick={() => setProfileOpen(false)}
                    className="flex items-center gap-2 rounded-lg px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-100"
                  >
                    <Sliders className="h-3.5 w-3.5" /> AI Configuration
                  </Link>
                  <button
                    onClick={handleLogout}
                    className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-xs font-medium text-red-600 hover:bg-red-50"
                  >
                    <LogOut className="h-3.5 w-3.5" /> Sign Out
                  </button>
                </div>
              )}
            </div>
          </div>
        </header>

        {/* Page Body */}
        <main className="mx-auto w-full max-w-7xl flex-1 p-4 sm:p-6">{children}</main>
      </div>
    </div>
  );
};
