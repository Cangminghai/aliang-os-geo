export interface SystemSlice {
  apiReady: boolean;
  loading: boolean;
  error: string | null;
  systemStatus: Record<string, any> | null;
  taskErrors: Record<string, any>[];
}

export const createSystemSlice = (): SystemSlice => ({
  apiReady: false,
  loading: false,
  error: null,
  systemStatus: null,
  taskErrors: [],
});
