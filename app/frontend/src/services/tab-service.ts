import { Settings } from '@/components/settings/settings';
import { PortfolioDashboard } from '@/components/dashboard/portfolio-dashboard';
import { StockIntelligence } from '@/components/dashboard/stock-intelligence';
import { FlowTabContent } from '@/components/tabs/flow-tab-content';
import { Flow } from '@/types/flow';
import { ReactNode, createElement } from 'react';

export interface TabData {
  type: 'flow' | 'settings' | 'dashboard' | 'intelligence';
  title: string;
  flow?: Flow;
  metadata?: Record<string, unknown>;
}

export class TabService {
  static createTabContent(tabData: TabData): ReactNode {
    switch (tabData.type) {
      case 'flow':
        if (!tabData.flow) {
          throw new Error('Flow tab requires flow data');
        }
        return createElement(FlowTabContent, { flow: tabData.flow });
      
      case 'settings':
        return createElement(Settings);

      case 'dashboard':
        return createElement(PortfolioDashboard);

      case 'intelligence':
        return createElement(StockIntelligence);
      
      default:
        throw new Error(`Unsupported tab type: ${tabData.type}`);
    }
  }

  static createFlowTab(flow: Flow): TabData & { content: ReactNode } {
    return {
      type: 'flow',
      title: flow.name,
      flow: flow,
      content: TabService.createTabContent({ type: 'flow', title: flow.name, flow }),
    };
  }

  static createSettingsTab(): TabData & { content: ReactNode } {
    return {
      type: 'settings',
      title: 'Settings',
      content: TabService.createTabContent({ type: 'settings', title: 'Settings' }),
    };
  }

  static createDashboardTab(): TabData & { content: ReactNode } {
    return {
      type: 'dashboard',
      title: '통합 자산',
      content: TabService.createTabContent({ type: 'dashboard', title: '통합 자산' }),
    };
  }

  static createStockIntelligenceTab(): TabData & { content: ReactNode } {
    return {
      type: 'intelligence',
      title: '종목별 판단',
      content: TabService.createTabContent({ type: 'intelligence', title: '종목별 판단' }),
    };
  }

  // Restore tab content for persisted tabs (used when loading from localStorage)
  static restoreTabContent(tabData: TabData): ReactNode {
    return TabService.createTabContent(tabData);
  }

  // Helper method to restore a complete tab from saved data
  static restoreTab(savedTab: TabData): TabData & { content: ReactNode } {
    switch (savedTab.type) {
      case 'flow':
        if (!savedTab.flow) {
          throw new Error('Flow tab requires flow data for restoration');
        }
        return TabService.createFlowTab(savedTab.flow);
      
      case 'settings':
        return TabService.createSettingsTab();

      case 'dashboard':
        return TabService.createDashboardTab();

      case 'intelligence':
        return TabService.createStockIntelligenceTab();
      
      default:
        throw new Error(`Cannot restore unsupported tab type: ${savedTab.type}`);
    }
  }
} 