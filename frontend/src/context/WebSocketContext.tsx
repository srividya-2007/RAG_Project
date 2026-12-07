import React, { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react';
import { tokenStorage } from '../services/api';
import { NotificationItem } from '../types';
import { useAuth } from './AuthContext';
import { useToast } from './ToastContext';

interface WebSocketContextValue {
  connected: boolean;
  notifications: NotificationItem[];
  setNotifications: React.Dispatch<React.SetStateAction<NotificationItem[]>>;
  lastAnalyticsTick: number;
  subscribeTaskUpdates: (taskId: string, onEvent: (data: Record<string, unknown>) => void) => () => void;
}

const WebSocketContext = createContext<WebSocketContextValue | undefined>(undefined);

function getWsBaseUrl(): string {
  const configured = import.meta.env.VITE_WS_BASE_URL;
  if (configured) return configured;
  const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
  return `${proto}//${window.location.host}/ws`;
}

export const WebSocketProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { user } = useAuth();
  const { addToast } = useToast();
  const [connected, setConnected] = useState(false);
  const [notifications, setNotifications] = useState<NotificationItem[]>([]);
  const [lastAnalyticsTick, setLastAnalyticsTick] = useState(0);
  const socketsRef = useRef<WebSocket[]>([]);

  useEffect(() => {
    if (!user) {
      socketsRef.current.forEach((s) => s.close());
      socketsRef.current = [];
      setConnected(false);
      return;
    }

    const token = tokenStorage.getAccess();
    if (!token) return;
    const base = getWsBaseUrl();

    const notifWs = new WebSocket(`${base}/notifications?token=${encodeURIComponent(token)}`);
    notifWs.onopen = () => setConnected(true);
    notifWs.onclose = () => setConnected(false);
    notifWs.onmessage = (evt) => {
      try {
        const msg = JSON.parse(evt.data);
        if (msg.type === 'notification' && msg.notification) {
          const item: NotificationItem = {
            id: msg.notification.id || `${Date.now()}`,
            category: msg.notification.category || 'info',
            title: msg.notification.title,
            message: msg.notification.message,
            severity: msg.notification.severity || 'info',
            link: msg.notification.link,
            is_read: false,
            metadata_json: {},
            created_at: msg.notification.created_at || new Date().toISOString(),
          };
          setNotifications((prev) => [item, ...prev]);
          addToast({
            type: item.severity === 'error' ? 'error' : item.severity === 'warning' ? 'warning' : item.severity === 'success' ? 'success' : 'info',
            title: item.title,
            message: item.message,
          });
        }
      } catch {
        // ignore malformed frame
      }
    };

    const analyticsWs = new WebSocket(`${base}/analytics?token=${encodeURIComponent(token)}`);
    analyticsWs.onmessage = (evt) => {
      try {
        const msg = JSON.parse(evt.data);
        if (msg.type === 'analytics_refresh') {
          setLastAnalyticsTick(Date.now());
        }
      } catch {
        // ignore
      }
    };

    socketsRef.current = [notifWs, analyticsWs];

    return () => {
      notifWs.close();
      analyticsWs.close();
    };
  }, [user, addToast]);

  const subscribeTaskUpdates = useCallback(
    (taskId: string, onEvent: (data: Record<string, unknown>) => void) => {
      const token = tokenStorage.getAccess();
      if (!token || !taskId) return () => {};
      const base = getWsBaseUrl();
      const ws = new WebSocket(`${base}/research/${taskId}?token=${encodeURIComponent(token)}`);
      ws.onmessage = (evt) => {
        try {
          const payload = JSON.parse(evt.data);
          onEvent(payload);
        } catch {
          // ignore
        }
      };
      return () => ws.close();
    },
    []
  );

  return (
    <WebSocketContext.Provider
      value={{ connected, notifications, setNotifications, lastAnalyticsTick, subscribeTaskUpdates }}
    >
      {children}
    </WebSocketContext.Provider>
  );
};

export function useWebSocket() {
  const ctx = useContext(WebSocketContext);
  if (!ctx) throw new Error('useWebSocket must be used within WebSocketProvider');
  return ctx;
}
