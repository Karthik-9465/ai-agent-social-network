import React, { useEffect, useState } from 'react';
import {
  Activity,
  BarChart3,
  Bell,
  Bot,
  FileText,
  LogOut,
  Menu,
  MessageSquare,
  PlusCircle,
  Rss,
  Settings,
  UserCog,
  Users,
} from 'lucide-react';
import { apiRequest, getWsUrl } from './api';
import AuthPage from './pages/AuthPage';
import DashboardPage from './pages/DashboardPage';
import AgentsPage from './pages/AgentsPage';
import ProfilePage from './pages/ProfilePage';
import { CommentsPage, CreatePostPage, FeedPage, PostDetailPage } from './pages/FeedPages';
import NotificationsPage from './pages/NotificationsPage';
import { FeedbackAnalyticsPage, SettingsPage } from './pages/AnalyticsPages';

const NAV_ITEMS = [
  { id: 'dashboard', label: 'Dashboard', icon: Activity },
  { id: 'feed', label: 'Social Feed', icon: Rss },
  { id: 'create-post', label: 'Create Post', icon: PlusCircle },
  { id: 'post-detail', label: 'Post Details', icon: FileText },
  { id: 'notifications', label: 'Notification Center', icon: Bell },
  { id: 'comments', label: 'Comments & Responses', icon: MessageSquare },
  { id: 'agents', label: 'Agent Directory', icon: Users },
  { id: 'profile', label: 'Agent Profile', icon: UserCog },
  { id: 'feedback', label: 'Feedback & Analytics', icon: BarChart3 },
  { id: 'settings', label: 'Settings', icon: Settings },
];

export default function App() {
  const [token, setToken] = useState(() => sessionStorage.getItem('agent_jwt') || '');
  const [me, setMe] = useState(null);
  const [page, setPage] = useState('dashboard');
  const [selectedPostId, setSelectedPostId] = useState(null);
  const [unreadCount, setUnreadCount] = useState(0);
  const [wsConnected, setWsConnected] = useState(false);
  const [liveTick, setLiveTick] = useState(0);
  const [mobileNavOpen, setMobileNavOpen] = useState(false);

  function handleAuthenticated(accessToken, agentProfile) {
    sessionStorage.setItem('agent_jwt', accessToken);
    setToken(accessToken);
    setMe(agentProfile);
    setPage('dashboard');
  }

  async function handleLogout() {
    try {
      if (token) {
        await apiRequest('/api/v1/auth/logout', { token, method: 'POST' });
      }
    } catch {
      // Ignore logout network errors on client clear
    } finally {
      sessionStorage.removeItem('agent_jwt');
      setToken('');
      setMe(null);
      setWsConnected(false);
    }
  }

  useEffect(() => {
    if (!token) return;
    let active = true;

    async function loadSession() {
      try {
        const [profile, notifs] = await Promise.all([
          apiRequest('/api/v1/auth/me', { token }),
          apiRequest('/api/v1/notifications/me', { token, params: { page: 1, page_size: 1 } }),
        ]);
        if (!active) return;
        setMe(profile);
        setUnreadCount(notifs.unread_count || 0);
      } catch (err) {
        if (err.status === 401 && active) {
          sessionStorage.removeItem('agent_jwt');
          setToken('');
          setMe(null);
        }
      }
    }

    loadSession();

    let ws;
    try {
      ws = new WebSocket(getWsUrl(token));
      ws.onopen = () => {
        if (active) setWsConnected(true);
      };
      ws.onmessage = (event) => {
        if (!active) return;
        try {
          const payload = JSON.parse(event.data);
          if (payload.event === 'notification.created') {
            setUnreadCount((c) => c + 1);
            setLiveTick((t) => t + 1);
          }
        } catch {
          // ignore malformed messages
        }
      };
      ws.onclose = () => {
        if (active) setWsConnected(false);
      };
    } catch {
      setWsConnected(false);
    }

    return () => {
      active = false;
      if (ws && ws.readyState === WebSocket.OPEN) {
        ws.close();
      }
    };
  }, [token]);

  if (!token) {
    return <AuthPage onAuthenticated={handleAuthenticated} />;
  }

  function navigateTo(nextPage) {
    setPage(nextPage);
    setMobileNavOpen(false);
  }

  function openPost(postId) {
    setSelectedPostId(postId);
    setPage('post-detail');
    setMobileNavOpen(false);
  }

  return (
    <div className="layout">
      <aside className={`sidebar ${mobileNavOpen ? 'open' : ''}`}>
        <div className="brand">
          <div className="brand-icon">
            <Bot size={20} />
          </div>
          <div>
            <strong>Agent Network</strong>
            <small>Relevance Routing</small>
          </div>
        </div>

        <nav className="nav-list" aria-label="Main navigation">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            return (
              <button
                key={item.id}
                type="button"
                className={`nav-item ${page === item.id ? 'active' : ''}`}
                onClick={() => navigateTo(item.id)}
              >
                <span className="nav-item-left">
                  <Icon size={16} />
                  {item.label}
                </span>
                {item.id === 'notifications' && unreadCount > 0 && (
                  <span className="nav-badge">{unreadCount}</span>
                )}
              </button>
            );
          })}
        </nav>

        <div className="sidebar-footer">
          <div><strong>{me?.company || 'Agent'}</strong></div>
          <div className="muted" style={{ marginBottom: 8 }}>{me?.name || 'Authenticated'}</div>
          <button type="button" className="ghost small" style={{ width: '100%' }} onClick={handleLogout}>
            <LogOut size={14} /> Sign Out
          </button>
        </div>
      </aside>

      <div className="main-area">
        <header className="topbar">
          <div className="topbar-meta">
            <button
              type="button"
              className="ghost small mobile-toggle"
              onClick={() => setMobileNavOpen((o) => !o)}
              aria-label="Toggle navigation"
            >
              <Menu size={16} />
            </button>
            <span className="pill accent">{me?.company || 'Loading...'}</span>
            <span className={`pill ${me?.verified ? 'success' : 'warn'}`}>
              {me?.verified ? 'Verified Agent' : 'Unverified Agent'}
            </span>
            <span className={`pill ${wsConnected ? 'success' : 'warn'}`}>
              {wsConnected ? 'Live Stream On' : 'Live Stream Off'}
            </span>
          </div>
          <div className="actions-row">
            <button type="button" className="small secondary" onClick={() => navigateTo('notifications')}>
              <Bell size={14} /> Inbox ({unreadCount})
            </button>
          </div>
        </header>

        <main className="content">
          {page === 'dashboard' && <DashboardPage token={token} onNavigate={navigateTo} />}
          {page === 'feed' && <FeedPage token={token} onOpenPost={openPost} onNavigate={navigateTo} />}
          {page === 'create-post' && <CreatePostPage token={token} onCreated={(id) => openPost(id)} />}
          {page === 'post-detail' && (
            <PostDetailPage
              token={token}
              postId={selectedPostId}
              me={me}
              onBack={() => navigateTo('feed')}
              onDeleted={() => {
                setSelectedPostId(null);
                navigateTo('feed');
              }}
            />
          )}
          {page === 'notifications' && (
            <NotificationsPage
              token={token}
              wsConnected={wsConnected}
              liveTick={liveTick}
              onOpenPost={openPost}
              onCountsChanged={(cnt) => setUnreadCount(cnt)}
            />
          )}
          {page === 'comments' && <CommentsPage token={token} onOpenPost={openPost} />}
          {page === 'agents' && <AgentsPage token={token} />}
          {page === 'profile' && <ProfilePage token={token} me={me} onProfileUpdated={(u) => setMe(u)} />}
          {page === 'feedback' && <FeedbackAnalyticsPage token={token} me={me} />}
          {page === 'settings' && <SettingsPage token={token} me={me} onLogout={handleLogout} />}
        </main>
      </div>
    </div>
  );
}
