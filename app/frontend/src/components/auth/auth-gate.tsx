import { FormEvent, ReactNode, useEffect, useState } from 'react';
import { LockKeyhole } from 'lucide-react';

import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Input } from '@/components/ui/input';

const API_BASE_URL = import.meta.env.VITE_API_URL || '';

export function AuthGate({ children }: { children: ReactNode }) {
  const [state, setState] = useState<'checking' | 'anonymous' | 'authenticated'>('checking');
  const [username, setUsername] = useState('klchoi');
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const checkSession = async () => {
    const response = await fetch(`${API_BASE_URL}/auth/session`, { credentials: 'include' });
    setState(response.ok ? 'authenticated' : 'anonymous');
  };

  useEffect(() => { void checkSession(); }, []);

  const login = async (event: FormEvent) => {
    event.preventDefault();
    setSubmitting(true); setError(null);
    try {
      const response = await fetch(`${API_BASE_URL}/auth/login`, {
        method: 'POST', credentials: 'include', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ username, password }),
      });
      if (!response.ok) throw new Error('아이디 또는 비밀번호가 올바르지 않습니다.');
      await checkSession();
      setPassword('');
    } catch (loginError) {
      setError(loginError instanceof Error ? loginError.message : '로그인에 실패했습니다.');
    } finally { setSubmitting(false); }
  };

  if (state === 'checking') return <div className="flex h-screen items-center justify-center bg-background text-sm text-muted-foreground">보안 세션 확인 중…</div>;
  if (state === 'authenticated') return <>{children}</>;

  return (
    <main className="flex min-h-screen items-center justify-center bg-background p-6">
      <Card className="w-full max-w-sm border-border/70 bg-card/90 shadow-2xl">
        <CardHeader className="items-center text-center">
          <div className="mb-2 rounded-full bg-primary/10 p-3 text-primary"><LockKeyhole size={24} /></div>
          <CardTitle>AI Finance 로그인</CardTitle>
          <p className="text-sm text-muted-foreground">개인 자산 정보 보호를 위해 로그인해 주세요.</p>
        </CardHeader>
        <CardContent>
          <form className="space-y-4" onSubmit={login}>
            <div className="space-y-1"><label htmlFor="login-username" className="text-sm font-medium">아이디</label><Input id="login-username" value={username} onChange={event => setUsername(event.target.value)} autoComplete="username" /></div>
            <div className="space-y-1"><label htmlFor="login-password" className="text-sm font-medium">비밀번호</label><Input id="login-password" type="password" value={password} onChange={event => setPassword(event.target.value)} autoComplete="current-password" /></div>
            {error && <p role="alert" className="text-sm text-red-400">{error}</p>}
            <Button className="w-full" type="submit" disabled={submitting}>{submitting ? '로그인 중…' : '로그인'}</Button>
          </form>
        </CardContent>
      </Card>
    </main>
  );
}
