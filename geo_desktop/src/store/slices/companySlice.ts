import type { CompanyIndexItem } from '../../types';

export interface CompanySlice {
  companies: CompanyIndexItem[];
  selectedProjectId: string;
}

export const createCompanySlice = (): CompanySlice => ({
  companies: [],
  selectedProjectId: '',
});
