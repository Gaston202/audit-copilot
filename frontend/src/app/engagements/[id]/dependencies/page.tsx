"use client";

import { useAppData } from "@/providers/AppDataContext";
import { DependenciesView } from "@/components/DependenciesView";

export default function DependenciesPage() {
  const { currentEngagement } = useAppData();
  if (!currentEngagement) return null;
  return <DependenciesView engagementId={currentEngagement.id} />;
}