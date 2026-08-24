import type { DeliveryTemplate } from '../../types';

export interface SettingsSlice {
  dbPath: string;
  settingsLoading: boolean;
  settings: Record<string, any> | null;
  templates: DeliveryTemplate[];
}

export const createSettingsSlice = (dbPath = '', templates: DeliveryTemplate[] = []): SettingsSlice => ({
  dbPath,
  settingsLoading: false,
  settings: null,
  templates,
});
