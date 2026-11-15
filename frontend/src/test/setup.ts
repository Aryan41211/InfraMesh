import { vi } from 'vitest';
import '@testing-library/jest-dom';

// Mock window.URL.createObjectURL so maplibre-gl can load in jsdom
Object.defineProperty(window.URL, 'createObjectURL', {
  writable: true,
  value: () => 'blob:mock-url',
});

// Mock HTMLCanvasElement.getContext to return a fake WebGL rendering context
HTMLCanvasElement.prototype.getContext = vi.fn(() => ({
  getContext: vi.fn(),
} as any));
