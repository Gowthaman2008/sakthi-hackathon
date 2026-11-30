import React, { createContext, useContext, useEffect, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { apiFetch } from '../../lib/api';
import type { Workspace } from '../../types/api';

interface Filters {
  from: string;
  to: string;
  product: string;
  line: string;
}

interface WorkspaceContextValue {
  workspaces: Workspace[];
  workspace: Workspace | null;
  setWorkspaceId: (id: number) => void;
  filters: Filters;
  setFilters: React.Dispatch<React.SetStateAction<Filters>>;
  isLoading: boolean;
  isError: boolean;
  error: Error | null;
  refetchWorkspaces: () => void;
}

const WorkspaceContext = createContext<WorkspaceContextValue | undefined>(undefined);

export function WorkspaceProvider({ children }: { children: React.ReactNode }) {
  const {
    data: workspaces = [],
    isLoading,
    isError,
    error,
    refetch,
  } = useQuery({
    queryKey: ['workspaces'],
    queryFn: () => apiFetch<Workspace[]>('/api/workspaces'),
    retry: 1,
  });

  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [filters, setFilters] = useState<Filters>({
    from: '',
    to: '',
    product: '',
    line: '',
  });

  useEffect(() => {
    if (workspaces.length > 0 && selectedId === null) {
      const syn = workspaces.find((w) => w.data_origin === 'SYNTHETIC') || workspaces[0];
      setSelectedId(syn.id);
    }
  }, [workspaces, selectedId]);

  const workspace = workspaces.find((w) => w.id === selectedId) || workspaces[0] || null;

  return (
    <WorkspaceContext.Provider
      value={{
        workspaces,
        workspace,
        setWorkspaceId: setSelectedId,
        filters,
        setFilters,
        isLoading,
        isError,
        error: (error as Error) || null,
        refetchWorkspaces: () => {
          refetch();
        },
      }}
    >
      {children}
    </WorkspaceContext.Provider>
  );
}

export function useWorkspace() {
  const ctx = useContext(WorkspaceContext);
  if (!ctx) throw new Error('useWorkspace must be used inside WorkspaceProvider');
  return ctx;
}
