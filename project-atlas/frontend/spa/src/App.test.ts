import { describe, it, expect } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/svelte';
import App from './App.svelte';

describe('App shell', () => {
  it('renders the Atlas top bar and toggles the theme', async () => {
    Object.defineProperty(window, 'matchMedia', {
      value: () => ({ matches: false, addEventListener() {}, removeEventListener() {} }),
    });
    render(App);
    expect(screen.getByRole("link", { name: /^Atlas$/ })).toBeInTheDocument();
    await fireEvent.click(screen.getByTestId('theme-toggle')); // system -> light
    await fireEvent.click(screen.getByTestId('theme-toggle')); // -> dark
    expect(document.documentElement.classList.contains('dark')).toBe(true);
  });
});
