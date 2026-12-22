"use client";

import { createContext, useContext, useState, type ReactNode } from "react";
import { keepPreviousData, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, queryString, type Filters, type Workspace } from "@/lib/data";
import { useToast } from "./providers";

const initial: Filters = { portfolio_id: "", owner: "", source: "", sector: "", start: "", as_of: "" };
function useWorkspaceState(demo: boolean) {
  const [filters, setFilters] = useState(initial);
  const [practice, setPractice] = useState<string[]>([]);
  const queryClient = useQueryClient();
  const toast = useToast();
  const root = demo ? "/demo" : "/workspace";
  const scope = queryString(demo ? { ...filters, practice: practice.join(",") } : filters);
  const query = useQuery({ queryKey: [demo ? "demo" : "private", "overview", scope],
    queryFn: () => api<Workspace>(root + scope), placeholderData: keepPreviousData });
  const update = (field: keyof Filters, value: string) => setFilters((current) => ({ ...current, [field]: value }));
  async function refresh(message: string) {
    await queryClient.invalidateQueries({ queryKey: [demo ? "demo" : "private"] });
    toast(message);
  }
  return { demo, root, filters, update, scope, query, practice, setPractice, refresh };
}
const Context = createContext<ReturnType<typeof useWorkspaceState> | null>(null);

export function WorkspaceProvider({ demo, children }: { demo: boolean; children: ReactNode }) {
  const value = useWorkspaceState(demo);
  return <Context.Provider value={value}>{children}</Context.Provider>;
}
export function useWorkspace() {
  const context = useContext(Context);
  if (!context) throw new Error("Workspace context is missing.");
  return context;
}
