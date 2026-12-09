import { Layout } from './components/Layout';
import { AuthGate } from './components/auth/auth-gate';
import { Toaster } from './components/ui/sonner';

export default function App() {
  return (
    <AuthGate>
      <Layout />
      <Toaster />
    </AuthGate>
  );
}
