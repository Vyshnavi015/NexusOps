import type { ReactNode } from 'react';
import { NavLink } from 'react-router-dom';
import { Activity, BarChart3, Bot, Boxes, LayoutDashboard, Rocket, Server } from 'lucide-react';

const NAV_ITEMS = [
  { to: '/', label: 'Overview', icon: LayoutDashboard, end: true },
  { to: '/services', label: 'Service Catalog', icon: Boxes, end: false },
  { to: '/analytics', label: 'Resource Intelligence', icon: BarChart3, end: false },
  { to: '/monitoring', label: 'Live Monitoring', icon: Activity, end: false },
  { to: '/assistant', label: 'AI Assistant', icon: Bot, end: false },
  { to: '/deployments', label: 'Self-Service Deploy', icon: Rocket, end: false },
];

export function Layout({ children }: { children: ReactNode }) {
  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark">
            <Server size={18} />
          </div>
          <div>
            <h1>NexusOps</h1>
            <span>Developer Portal</span>
          </div>
        </div>

        <nav className="nav" aria-label="Primary navigation">
          {NAV_ITEMS.map(({ to, label, icon: Icon, end }) => (
            <NavLink
              key={to}
              to={to}
              end={end}
              className={({ isActive }) => `nav-link${isActive ? ' active' : ''}`}
            >
              <Icon size={17} />
              <span>{label}</span>
            </NavLink>
          ))}
        </nav>

        <div className="sidebar-footer">
          <div>Phase 3 — Portal &amp; Observability</div>
          <div style={{ marginTop: 4 }}>No fabricated metrics</div>
        </div>
      </aside>

      <main className="main-content">{children}</main>
    </div>
  );
}
