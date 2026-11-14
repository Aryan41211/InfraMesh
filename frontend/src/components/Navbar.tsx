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

export function Navbar() {
  const navItems = [
    { path: '/', label: 'Dashboard', icon: LayoutDashboard },
    { path: '/assets', label: 'Assets', icon: PanelLeft },
    { path: '/map', label: 'Map', icon: Map },
    { path: '/scenarios', label: 'Scenarios', icon: Activity },
    { path: '/simulations', label: 'Simulations', icon: Settings },
    { path: '/conditions', label: 'Conditions', icon: List },
  ];

  return (
    <nav className="fixed top-0 left-0 w-64 h-full bg-slate-900 text-white p-4">
      <div className="mb-8">
        <Link to="/" className="text-xl font-bold flex items-center gap-2">
          <Map className="w-6 h-6" />
          <span>InfraMesh</span>
        </Link>
      </div>
      <div className="space-y-2">
        {navItems.map((item) => (
          <NavLink
            key={item.path}
            to={item.path}
            className={({ isActive }) =>
              `flex items-center gap-3 px-3 py-2 rounded-lg transition-colors ${
                isActive
                  ? 'bg-slate-700 text-white'
                  : 'text-slate-300 hover:bg-slate-800'
              }`
            }
          >
            <item.icon className="w-5 h-5" />
            {item.label}
          </NavLink>
        ))}
      </div>
      <div className="absolute bottom-4 left-4 right-4">
        <p className="text-xs text-slate-400 text-center">
          Simulation Testbed v1.0
        </p>
      </div>
    </nav>
  );
}
