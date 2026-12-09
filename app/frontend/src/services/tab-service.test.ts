import { describe, expect, it } from 'vitest';

import { TabService } from './tab-service';


describe('TabService dashboard integration', () => {
  it('creates a stable portfolio dashboard tab', () => {
    const tab = TabService.createDashboardTab();

    expect(tab.type).toBe('dashboard');
    expect(tab.title).toBe('통합 자산');
    expect(tab.content).toBeTruthy();
  });

  it('creates a separate stock intelligence tab', () => {
    const tab = TabService.createStockIntelligenceTab();

    expect(tab.type).toBe('intelligence');
    expect(tab.title).toBe('종목별 판단');
    expect(tab.content).toBeTruthy();
  });
});
