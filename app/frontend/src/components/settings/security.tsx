import { FormEvent, useState } from 'react';

import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';

const API_BASE_URL = import.meta.env.VITE_API_URL || '';

export function SecuritySettings() {
  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmation, setConfirmation] = useState('');
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const submit = async (event: FormEvent) => {
    event.preventDefault(); setMessage(null); setError(null);
    if (newPassword !== confirmation) { setError('새 비밀번호가 서로 일치하지 않습니다.'); return; }
    if (newPassword.length < 12) { setError('새 비밀번호는 12자 이상이어야 합니다.'); return; }
    const response = await fetch(`${API_BASE_URL}/auth/change-password`, {
      method: 'POST', credentials: 'include', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }),
    });
    if (!response.ok) { setError(response.status === 400 ? '현재 비밀번호를 확인해 주세요.' : '비밀번호 변경에 실패했습니다.'); return; }
    setCurrentPassword(''); setNewPassword(''); setConfirmation('');
    setMessage('비밀번호가 변경되었습니다. 다시 로그인해 주세요.');
    window.setTimeout(() => window.location.reload(), 1500);
  };

  return (
    <div className="max-w-lg space-y-5">
      <div><h2 className="text-xl font-semibold">보안</h2><p className="mt-1 text-sm text-muted-foreground">로그인 비밀번호를 변경합니다. 변경 시 기존 로그인 세션은 모두 종료됩니다.</p></div>
      <form className="space-y-4" onSubmit={submit}>
        <PasswordField id="current-password" label="현재 비밀번호" value={currentPassword} onChange={setCurrentPassword} autoComplete="current-password" />
        <PasswordField id="new-password" label="새 비밀번호" value={newPassword} onChange={setNewPassword} autoComplete="new-password" />
        <PasswordField id="confirm-password" label="새 비밀번호 확인" value={confirmation} onChange={setConfirmation} autoComplete="new-password" />
        {error && <p role="alert" className="text-sm text-red-400">{error}</p>}
        {message && <p className="text-sm text-emerald-400">{message}</p>}
        <Button type="submit">비밀번호 변경</Button>
      </form>
    </div>
  );
}

function PasswordField({ id, label, value, onChange, autoComplete }: { id: string; label: string; value: string; onChange: (value: string) => void; autoComplete: string }) {
  return <div className="space-y-1"><label htmlFor={id} className="text-sm font-medium">{label}</label><Input id={id} type="password" value={value} onChange={event => onChange(event.target.value)} autoComplete={autoComplete} /></div>;
}
