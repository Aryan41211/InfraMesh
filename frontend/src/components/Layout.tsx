import {
  useCallback,
  useState,
  useEffect,
} from 'react';
import { Outlet, useLocation } from 'react-router-dom';
import { Navbar } from './Navbar';
import {
  Menu,
  Map,
  PanelLeft,
  LayoutDashboard,
  Settings,
  Activity,
  List,
} from 'lucide-react';

const NAV_ITEMS = [
  { path: '/', label: 'Overview', icon: LayoutDashboard },
  { path: '/assets', label: 'Assets', icon: PanelLeft },
  { path: '/map', label: 'Map', icon: Map },
  { path: '/scenarios', label: 'Scenarios', icon: Activity },
  { path: '/simulations', label: 'Simulations', icon: Settings },
  { path: '/conditions', label: 'Conditions', icon: List },
];

export function Layout() {
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const location = useLocation();

  // Close sidebar on route change
  const handleRouteChange = useCallback(() => {
    setSidebarOpen(false);
  }, []);

  useEffect(() => {
    handleRouteChange();
  }, [handleRouteChange, location.pathname]);

  const isActive = (path: string) => location.pathname === path;

  // Lock body scroll when the mobile sidebar is open so the backdrop
  // doesn't scroll behind the overlay.
  useEffect(() => {
    if (sidebarOpen) {
      document.body.style.overflow = 'hidden';
    } else {
      document.body.style.overflow = '';
    }
    return () => {
      document.body.style.overflow = '';
    };
  }, [sidebarOpen]);

  return (
    <div className="page relative h-screen overflow-y-auto">
      {/* Mobile topbar - only visible on mobile */}
      <div className="mobile-topbar">
        <button
          onClick={() => setSidebarOpen((prev) => !prev)}
          className="p-2 text-slate-600 hover:bg-slate-100 rounded-lg transition-colors"
          aria-label="Toggle navigation"
          aria-expanded={sidebarOpen}
        >
          <Menu className="w-5 h-5" />
        </button>
        <div className="flex items-center gap-2">
          <Map className="w-5 h-5 text-slate-600" />
          <span className="text-sm font-semibold text-slate-900">InfraMesh</span>
        </div>
        <div className="w-8" /> {/* spacer for balance */}
      </div>

      {/* Sidebar overlay (mobile only) */}
      {sidebarOpen && (
        <div
          className="sidebar-overlay block md:hidden"
          onClick={() => setSidebarOpen(false)}
          aria-hidden="true"
        />
      )}

      {/* Sidebar */}
      <aside
        className={`sidebar transition-transform duration-300 ease-in-out ${
          sidebarOpen ? 'translate-x-0' : '-translate-x-full'
        } md:fixed md:translate-x-0 md:z-40`}
        aria-label="Main navigation"
      >
        <Navbar items={NAV_ITEMS} isActive={isActive} />
      </aside>

      {/* Main content area */}
      <main
        className={`main-content transition-all duration-300 md:ml-64 overflow-y-auto h-full ${sidebarOpen ? 'md:translate-x-64' : ''}`}
      >
        <Outlet context={{ sidebarOpen, setSidebarOpen }} />
      </main>
    </div>
  );
}

export default Layout;