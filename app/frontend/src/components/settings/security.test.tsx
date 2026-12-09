// @vitest-environment jsdom
import '@testing-library/jest-dom/vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { SecuritySettings } from './security';

describe('SecuritySettings', () => {
  afterEach(() => { cleanup(); vi.restoreAllMocks(); });

  it('changes the signed-in users password', async () => {
    const fetchMock = vi.fn(() => Promise.resolve({ ok: true, status: 204, json: async () => ({}) }));
    vi.stubGlobal('fetch', fetchMock);
    render(<SecuritySettings />);

    fireEvent.change(screen.getByLabelText('현재 비밀번호'), { target: { value: 'old-password' } });
    fireEvent.change(screen.getByLabelText('새 비밀번호'), { target: { value: 'new-password-123!' } });
    fireEvent.change(screen.getByLabelText('새 비밀번호 확인'), { target: { value: 'new-password-123!' } });
    fireEvent.click(screen.getByRole('button', { name: '비밀번호 변경' }));

    await waitFor(() => expect(screen.getByText('비밀번호가 변경되었습니다. 다시 로그인해 주세요.')).toBeInTheDocument());
    expect(fetchMock).toHaveBeenCalledWith(expect.stringMatching(/\/auth\/change-password$/), expect.objectContaining({ method: 'POST', credentials: 'include' }));
  });
});
