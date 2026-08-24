import type { ArticleQueue, TaskStateEvent } from '../../types';

export type ProjectJson = Record<string, any>;

export interface ProjectSlice {
  projectLoading: boolean;
  projectError: string | null;
  snapshot: ProjectJson | null;
  companyWorkspace: ProjectJson | null;
  contentWorkspace: ProjectJson | null;
  deliveryWorkspace: ProjectJson | null;
  taskEvents: TaskStateEvent[];
  taskEventsLoading: boolean;
  articleQueues: ArticleQueue[];
}

export const createProjectSlice = (): ProjectSlice => ({
  projectLoading: false,
  projectError: null,
  snapshot: null,
  companyWorkspace: null,
  contentWorkspace: null,
  deliveryWorkspace: null,
  taskEvents: [],
  taskEventsLoading: false,
  articleQueues: [],
});
