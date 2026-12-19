"use client";

import { useEffect, useState } from "react";
import { ChevronRight } from "lucide-react";
import { api } from "@/lib/api";
import type { RunListItem } from "@/lib/types";

interface BatchHistoryTableProps {
  activeRunId: string | null;
  onSelectRun: (runId: string) => void;
}

export function BatchHistoryTable({ activeRunId, onSelectRun }: BatchHistoryTableProps) {
  const [runs, setRuns] = useState<RunListItem[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api
      .listRuns()
      .then((res) => setRuns(res.runs))
      .finally(() => setLoading(false));
  }, [activeRunId]);

  if (loading) {
    return <div className="py-10 text-[13px] text-inkSecondary">Loading persisted runs…</div>;
  }

  return (
    <div className="overflow-x-auto border-y border-hairline">
      <table className="w-full min-w-[700px] text-left border-collapse">
        <thead>
          <tr className="border-b border-hairline text-[12px] font-medium text-inkSecondary">
            <th className="py-3 pr-4">Batch ID</th>
            <th className="py-3 px-3">Run ID</th>
            <th className="py-3 px-3">Scenario</th>
            <th className="py-3 px-3">Source</th>
            <th className="py-3 px-3">Coverage</th>
            <th className="py-3 px-3">Created</th>
            <th className="py-3 pl-3 text-right">Action</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-hairline text-[13px]">
          {runs.map((r) => {
            const active = r.run_id === activeRunId;
            return (
              <tr
                key={r.run_id}
                onClick={() => onSelectRun(r.run_id)}
                className={`h-[50px] cursor-pointer transition-colors ${
                  active ? "bg-accentSoft/45" : "hover:bg-sidebar"
                }`}
              >
                <td className="py-2 pr-4 font-medium text-ink">{r.batch_id}</td>
                <td className="py-2 px-3 font-mono text-[12px] text-inkSecondary">{r.run_id}</td>
                <td className="py-2 px-3 text-ink capitalize">{r.scenario.replace(/_/g, " ")}</td>
                <td className="py-2 px-3 text-inkSecondary capitalize">{r.source_type}</td>
                <td className="py-2 px-3">
                  <span
                    className={`text-[12px] font-medium ${
                      r.coverage_status === "full" ? "text-statusSuccess" : "text-statusWarning"
                    }`}
                  >
                    {r.coverage_status}
                  </span>
                </td>
                <td className="py-2 px-3 text-[12px] text-inkSecondary tabular-nums">
                  {r.created_at.replace("T", " ").replace("Z", "")}
                </td>
                <td className="py-2 pl-3 text-right">
                  <span className="inline-flex items-center gap-0.5 font-medium text-accent">
                    {active ? "Active" : "Open"}
                    <ChevronRight className="h-3.5 w-3.5" />
                  </span>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
