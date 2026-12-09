// @vitest-environment jsdom
import '@testing-library/jest-dom/vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { AuthGate } from './auth-gate';

function response(status: number, json?: unknown) {
  return Promise.resolve({ ok: status >= 200 && status < 300, status, json: async () => json });
}

describe('AuthGate', () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it('shows login before rendering protected content', async () => {
    vi.stubGlobal('fetch', vi.fn(() => response(401, { detail: 'Authentication required' })));

    render(<AuthGate><div>private dashboard</div></AuthGate>);

    expect(await screen.findByLabelText('아이디')).toBeInTheDocument();
    expect(screen.queryByText('private dashboard')).not.toBeInTheDocument();
  });

  it('logs in and renders protected content', async () => {
    let sessionChecks = 0;
    const fetchMock = vi.fn((input: RequestInfo | URL) => {
      if (!String(input).endsWith('/auth/session')) return response(204);
      sessionChecks += 1;
      return response(sessionChecks === 1 ? 401 : 200, { username: 'klchoi' });
    });
    vi.stubGlobal('fetch', fetchMock);
    render(<AuthGate><div>private dashboard</div></AuthGate>);

    fireEvent.change(await screen.findByLabelText('아이디'), { target: { value: 'klchoi' } });
    fireEvent.change(screen.getByLabelText('비밀번호'), { target: { value: 'initial-password' } });
    fireEvent.click(screen.getByRole('button', { name: '로그인' }));

    await waitFor(() => expect(screen.getByText('private dashboard')).toBeInTheDocument());
    expect(fetchMock).toHaveBeenCalledWith(expect.stringMatching(/\/auth\/login$/), expect.objectContaining({ credentials: 'include', method: 'POST' }));
  });
});
