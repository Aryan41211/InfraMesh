# InfraMesh Frontend Documentation

## Table of Contents

1. [Overview](#overview)
2. [Technology Stack](#technology-stack)
3. [Project Structure](#project-structure)
4. [Getting Started](#getting-started)
5. [Design System](#design-system)
6. [Component Conventions](#component-conventions)
7. [Routing](#routing)
8. [API Integration](#api-integration)
9. [Map Configuration](#map-configuration)
10. [Testing](#testing)
11. [Build and Development Commands](#build-and-development-commands)
12. [Known Limitations](#known-limitations)

---

## Overview

The InfraMesh frontend is a React + TypeScript application built with Vite. It provides a research-grade interface for infrastructure simulation and resilience analysis, allowing users to explore infrastructure assets, configure disruption scenarios, execute coupled power→water simulations, and analyze condition observability results.

The frontend communicates with a FastAPI backend via REST APIs proxied through Vite's development server.

---

## Technology Stack

| Technology | Version | Purpose |
|------------|---------|---------|
| React | 18.2.0 | UI framework |
| TypeScript | 5.3.0 | Type-safe JavaScript |
| Vite | 5.0.0 | Build tool and dev server |
| React Router | 6.20.0 | Client-side routing |
| Tailwind CSS | 3.4.19 | Utility-first CSS framework |
| PostCSS | 8.5.33 | CSS processing |
| Autoprefixer | 10.6.2 | CSS vendor prefixing |
| TanStack Query | 5.107.1 | Server state management |
| React Hook Form | 7.92.0 | Form management |
| Zod | 4.6.7 | Schema validation |
| @hookform/resolvers | 7.0.6 | Zod resolver for React Hook Form |
| Lucide React | 0.294.0 | Icon library |
| MapLibre GL | 3.6.0 | Geospatial visualization |
| Axios | 1.6.0 | HTTP client |
| Vitest | 2.1.8 | Unit testing |
| Playwright | 1.65.1 | E2E testing |

---

## Project Structure

```
frontend/
├── src/
│   ├── components/          # React components
│   │   ├── AssetList.tsx
│   │   ├── AssetList.test.tsx
│   │   ├── ConditionObservability.tsx
│   │   ├── ConditionObservability.test.tsx
│   │   ├── Dashboard.tsx
│   │   ├── Dashboard.test.tsx
│   │   ├── Layout.tsx
│   │   ├── MapView.tsx
│   │   ├── MapView.test.tsx
│   │   ├── MetricsView.tsx
│   │   ├── MetricsView.test.tsx
│   │   ├── Navbar.tsx
│   │   ├── Navbar.test.tsx
│   │   ├── ScenarioBuilder.tsx
│   │   ├── ScenarioBuilder.test.tsx
│   │   ├── SimulationView.tsx
│   │   ├── SimulationView.test.tsx
│   │   └── geoUtils.ts
│   ├── services/
│   │   ├── api.ts           # Axios API client
│   │   ├── query.ts         # TanStack Query hooks
│   │   └── validation.ts    # Zod validation schemas
│   ├── test/
│   │   └── setup.ts         # Vitest setup
│   ├── types.ts             # TypeScript type definitions
│   ├── index.css            # Global styles and design tokens
│   ├── main.tsx             # Application entry point
│   └── App.tsx              # Root component with routing
├── e2e/                     # Playwright E2E tests
│   ├── assets.spec.ts
│   ├── conditions.spec.ts
│   ├── dashboard.spec.ts
│   ├── scenarios.spec.ts
│   └── simulations.spec.ts
├── index.html               # HTML entry point
├── package.json             # Dependencies and scripts
├── playwright.config.ts     # Playwright configuration
├── tsconfig.json            # TypeScript configuration
├── tsconfig.node.json       # Node.js TypeScript configuration
├── vite.config.ts           # Vite configuration
└── vitest.config.ts         # Vitest configuration
```

---

## Getting Started

### Prerequisites

- Python 3.12+ (for backend)
- Node.js 18+ and npm (for frontend)

### Backend Setup

1. Install backend dependencies:
   ```powershell
   pip install -r requirements.txt
   ```

2. Start the backend:
   ```powershell
   $env:PYTHONPATH="src"
   python -m uvicorn inframesh.api.main:app --host 127.0.0.1 --port 8000
   ```

### Frontend Setup

1. Install frontend dependencies:
   ```powershell
   cd frontend
   npm install
   ```

2. Start the development server:
   ```powershell
   cd frontend
   npm run dev
   ```

3. Open the application:
   ```
   http://127.0.0.1:5173
   ```

### Using the Launch Script

The project includes a `start.ps1` script that starts both backend and frontend:

```powershell
.\start.ps1
```

---

## Design System

The frontend uses Tailwind CSS with a custom design system defined in `src/index.css` and `tailwind.config.js`.

### Color Palette

| Purpose | Color | Usage |
|---------|-------|-------|
| Background | `#f8fafc` (slate-50) | Main application background |
| Surface | `#ffffff` (white) | Cards, modals, tables |
| Elevated | `#f1f5f9` (slate-100) | Elevated surfaces |
| Navigation | `#0f172a` (slate-900) | Sidebar background |
| Navigation Surface | `#1e293b` (slate-850) | Sidebar sub-surfaces |
| Primary | `#1d4ed8` (blue-700) | Primary actions, links |
| Primary Hover | `#1e40af` (blue-800) | Primary hover state |
| Text Primary | `#0f172a` (slate-900) | Headings, important text |
| Text Secondary | `#475569` (slate-600) | Body text, labels |
| Text Muted | `#64748b` (slate-500) | Captions, helper text |
| Border | `#cbd5e1` (slate-200) | Borders, dividers |

### Domain Colors

| Domain | Color | Usage |
|--------|-------|-------|
| Power | `#d97706` (amber-600) | Power infrastructure |
| Water | `#0ea5e9` (sky-500) | Water infrastructure |
| Transport | `#0891b2` (cyan-600) | Transport infrastructure |
| Facility | `#b45309` (amber-700) | Facilities |

### Semantic Colors

| Status | Background | Text | Border | Usage |
|--------|-----------|------|--------|-------|
| Active | `#ecfdf5` | `#14532d` | `#bbf7d0` | Active status |
| Inactive | `#f8fafc` | `#475569` | `#cbd5e1` | Inactive status |
| Out of Service | `#fffbeb` | `#713f12` | `#fde68a` | Out of service |
| Completed | `#ecfdf5` | `#14532d` | `#bbf7d0` | Completed runs |
| Running | `#eff6ff` | `#1e3a8a` | `#bfdbfe` | Running runs |
| Failed | `#fef2f2` | `#7f1d1d` | `#fecaca` | Failed runs |

### Typography

| Element | Size | Weight | Usage |
|---------|------|--------|-------|
| h1 | 2.25rem | 700 | Page titles |
| h2 | 1.875rem | 700 | Section titles |
| h3 | 1.5rem | 600 | Card titles |
| h4 | 1.25rem | 600 | Subsection titles |
| h5 | 1.125rem | 600 | Small headings |
| h6 | 1rem | 600 | Labels |
| body | 0.9375rem | 400 | Body text |
| body-lg | 1rem | 400 | Large body text |
| label | 0.875rem | 500 | Form labels |
| caption | 0.75rem | 500 | Captions, metadata |
| mono | varies | 400 | Technical identifiers |

### Spacing

| Token | Value | Usage |
|-------|-------|-------|
| xs | 0.25rem | Tight spacing |
| sm | 0.5rem | Small spacing |
| md | 0.75rem | Medium spacing |
| lg | 1rem | Standard spacing |
| xl | 1.25rem | Large spacing |
| 2xl | 1.5rem | Extra large spacing |
| page | 2rem | Page padding |

---

## Component Conventions

### Component Structure

All components follow these conventions:

1. **Named exports**: All components are named exports
2. **Props interface**: Components use TypeScript interfaces for props
3. **Default props**: Optional props have sensible defaults
4. **Tailwind classes**: Styling uses Tailwind utility classes
5. **Accessibility**: Components include ARIA labels and keyboard navigation

### Example Component

```tsx
import { useState } from 'react';

export function MyComponent({ title }: { title: string }) {
  const [value, setValue] = useState('');

  return (
    <div className="card">
      <div className="card-header">
        <h2 className="card-title">{title}</h2>
      </div>
      <div className="card-body">
        <input
          type="text"
          value={value}
          onChange={(e) => setValue(e.target.value)}
          className="form-input"
          placeholder="Enter value..."
        />
      </div>
    </div>
  );
}
```

### Form Components

Forms use React Hook Form with Zod validation:

```tsx
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';

const schema = z.object({
  name: z.string().min(1, 'Name is required'),
  value: z.coerce.number().min(0, 'Value must be non-negative'),
});

type FormData = z.infer<typeof schema>;

export function MyForm() {
  const form = useForm<FormData>({
    resolver: zodResolver(schema),
    defaultValues: { name: '', value: 0 },
  });

  const onSubmit = (data: FormData) => {
    console.log(data);
  };

  return (
    <form onSubmit={form.handleSubmit(onSubmit)} className="space-y-4">
      <div className="form-field">
        <label className="form-label">Name</label>
        <input
          {...form.register('name')}
          className={`form-input ${
            form.formState.errors.name ? 'border-red-500' : ''
          }`}
        />
        {form.formState.errors.name && (
          <p className="form-error">{form.formState.errors.name.message}</p>
        )}
      </div>
      <button type="submit" className="btn btn-primary">Submit</button>
    </form>
  );
}
```

---

## Routing

The application uses React Router v6 with client-side routing. Routes are defined in `src/App.tsx`:

| Route | Component | Description |
|-------|-----------|-------------|
| `/` | Dashboard | Infrastructure overview dashboard |
| `/assets` | AssetList | Infrastructure asset inventory |
| `/map` | MapView | Geographic infrastructure visualization |
| `/scenarios` | ScenarioBuilder | Disruption scenario configuration |
| `/simulations` | SimulationView | Simulation execution and monitoring |
| `/conditions/:runId` | ConditionObservability | Condition observability results |
| `/conditions` | ConditionObservability | Run selection page |

All routes are wrapped in a `Layout` component that provides a persistent sidebar navigation and mobile topbar.

---

## API Integration

The frontend communicates with the FastAPI backend via Axios. API functions are defined in `src/services/api.ts` and follow this pattern:

```tsx
export const listAssets = (domain?: string) =>
  api.get<Asset[]>('/assets/', { params: domain ? { domain } : undefined });
```

### Data Fetching

Data fetching uses TanStack Query (React Query) hooks defined in `src/services/query.ts`:

```tsx
export function useAssets(domain?: string) {
  return useQuery({
    queryKey: queryKeys.assets(domain),
    queryFn: () => listAssets(domain).then((r) => r.data),
    staleTime: 5 * 60 * 1000,
  });
}
```

Benefits of TanStack Query:
- Automatic caching and background refetching
- Loading and error states
- Query deduplication
- Cache invalidation on mutations

### Mutations

Write operations use `useMutation` with cache invalidation:

```tsx
export function useCreateScenario() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (scenario: {...}) =>
      createScenario(scenario).then((r) => r.data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.scenarios() });
    },
  });
}
```

---

## Map Configuration

The frontend uses MapLibre GL JS for geospatial visualization. The map is configured in `src/components/MapView.tsx`:

- **Style**: `https://demotiles.maplibre.org/style.json` (demotiles)
- **Center**: [73.85, 18.52] (Pune, India area)
- **Zoom**: 11
- **Layers**: Asset points colored by domain (power, water, transport, facility)

### Map Features

- Domain-based color coding
- Domain filtering
- Zoom controls
- Reset view
- Fit-to-data
- Asset selection (click to view details)
- Loading and error states

### Limitations

- Map tiles are served from demotiles.maplibre.org (public demo tiles)
- Assets without valid geographic coordinates are not plotted on the map
- No offline tile caching

---

## Testing

### Unit Tests (Vitest)

Unit tests use Vitest with React Testing Library. Tests are colocated with components:

```powershell
# Run all frontend tests
cd frontend
npm test

# Run tests in watch mode
cd frontend
npm run test:ui
```

### E2E Tests (Playwright)

E2E tests use Playwright. Tests are in `frontend/e2e/`:

```powershell
# Install Playwright browsers (first time only)
cd frontend
npx playwright install chromium

# Start backend and frontend servers, then run tests
cd frontend
npx playwright test
```

E2E tests cover:
- Dashboard rendering and navigation
- Asset list and filtering
- Scenario creation and simulation
- Condition observability

Note: E2E tests require the backend and frontend servers to be running.

---

## Build and Development Commands

| Command | Description |
|---------|-------------|
| `npm run dev` | Start development server (port 5173) |
| `npm run build` | Build for production |
| `npm run preview` | Preview production build |
| `npm test` | Run unit tests |
| `npm run test:ui` | Run tests in watch mode |

### Backend Commands

| Command | Description |
|---------|-------------|
| `pip install -r requirements.txt` | Install backend dependencies |
| `python -m uvicorn inframesh.api.main:app --host 127.0.0.1 --port 8000` | Start backend server |
| `.\start.ps1` | Start both backend and frontend |

---

## Known Limitations

1. **Map tiles**: Uses public demo tiles from demotiles.maplibre.org. May have rate limits or availability issues.
2. **E2E tests**: Require backend and frontend servers to be running before execution.
3. **KY4 benchmark**: The KY4 water network has solver feasibility issues on 48-hour horizons. The bounded 12-hour design is used as a substitute.
4. **No dark mode**: Only light theme is supported.
5. **No user authentication**: The application does not have user login/registration.
6. **No data export**: Results cannot be exported from the frontend.
7. **SimBench**: Not integrated due to licensing (ODbL/DCL/GFDL).

---

## Migration Guide

### From Legacy CSS to Tailwind

The frontend was migrated from raw HTML/CSS to Tailwind CSS. Key changes:
- All components now use Tailwind utility classes
- Design tokens are defined in `tailwind.config.js`
- Global styles are in `src/index.css`
- Components no longer use inline styles or separate CSS files

### From Manual State to TanStack Query

Data fetching was migrated from manual `useEffect` + `useState` to TanStack Query hooks. Benefits:
- Automatic caching and background refetching
- Consistent loading and error states
- Query deduplication
- Cache invalidation on mutations

### From Manual Forms to React Hook Form + Zod

Form handling was migrated from manual state management to React Hook Form with Zod validation. Benefits:
- Built-in form state management
- Schema-based validation
- Better error handling
- Reduced boilerplate
