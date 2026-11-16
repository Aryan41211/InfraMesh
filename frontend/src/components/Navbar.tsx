import {
  Link,
  NavLink,
} from 'react-router-dom';
import {
  PanelLeft,
  Map,
  LayoutDashboard,
  Settings,
  Activity,
  List,
} from 'lucide-react';

type NavItem = {
  path: string;
  label: string;
  icon: React.ElementType;
};

interface NavbarProps {
  items?: NavItem[];
  isActive?: (path: string) => boolean;
}

export function Navbar({ items, isActive }: NavbarProps = {}) {
  const navItems = items || [
    { path: '/', label: 'Dashboard', icon: LayoutDashboard },
    { path: '/assets', label: 'Assets', icon: PanelLeft },
    { path: '/map', label: 'Map', icon: Map },
    { path: '/scenarios', label: 'Scenarios', icon: Activity },
    { path: '/simulations', label: 'Simulations', icon: Settings },
    { path: '/conditions', label: 'Conditions', icon: List },
  ];

  const checkIsActive = isActive || ((path: string) => {
    // Default: exact match for root, otherwise startsWith
    if (path === '/') return window.location.pathname === '/';
    return window.location.pathname === path;
  });

  return (
    <div className="flex flex-col h-full">
      <div className="mb-8 mt-2 mx-4">
        <Link to="/" className="flex items-center gap-2.5 text-white" aria-label="InfraMesh home">
          <Map className="w-6 h-6 text-primary-400" aria-hidden="true" />
          <span className="text-sm font-semibold tracking-tight">InfraMesh</span>
        </Link>
        <p className="text-xs text-slate-500 mt-1">
          Simulation Testbed v1.0
        </p>
      </div>
      <nav className="flex-1 space-y-1 mx-2" aria-label="Main navigation">
        {navItems.map((item) => {
          const active = checkIsActive(item.path);
          return (
            <NavLink
              key={item.path}
              to={item.path}
              aria-current={active ? 'page' : undefined}
              aria-label={item.label}
              className={({ isActive: navActive }) => {
                const isActiveRoute = active || navActive;
                return `nav-link ${isActiveRoute ? 'nav-link-active' : ''}`;
              }}
            >
              <item.icon className="w-5 h-5" aria-hidden="true" />
              <span className="text-sm">{item.label}</span>
            </NavLink>
          );
        })}
      </nav>
      <div className="mt-auto mx-4 mb-6">
        <p className="text-xs text-slate-500 text-center">
          Research Testbed — Not a live SCADA system
        </p>
      </div>
    </div>
  );
}

