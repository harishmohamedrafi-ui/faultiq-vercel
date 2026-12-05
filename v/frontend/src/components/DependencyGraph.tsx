import React, { useMemo } from "react";
import {
  ReactFlow,
  Background,
  Controls,
  Handle,
  Position,
  type Edge,
  type Node,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";

interface TopoNode {
  id: string;
  display_name: string;
  criticality: string;
  domain: string;
  status: string;
  latency_ms: number;
  error_rate: number;
  shed_load: boolean;
}

const POSITIONS: Record<string, { x: number; y: number }> = {
  "osm-evaluation-portal": { x: 40, y: 30 },
  "osm-answer-sheet-ingest": { x: 40, y: 150 },
  "osm-scan-processor": { x: 310, y: 150 },
  "auth-service": { x: 310, y: 30 },
  "checkout-service": { x: 580, y: 30 },
  "payment-gateway": { x: 840, y: 30 },
  "order-service": { x: 580, y: 150 },
  "inventory-service": { x: 840, y: 150 },
  "recommendation-engine": { x: 580, y: 270 },
  "analytics-collector": { x: 40, y: 270 },
};

function ServiceNodeCard({ data }: { data: TopoNode & { highlight?: boolean } }) {
  const border =
    data.status === "critical"
      ? "border-rose-500 bg-rose-950/80 text-rose-100"
      : data.status === "degraded"
      ? "border-amber-400 bg-amber-950/70 text-amber-100"
      : data.status === "isolated"
      ? "border-indigo-400 bg-indigo-950/70 text-indigo-100"
      : "border-emerald-500/60 bg-slate-900/95 text-slate-100";

  return (
    <div
      className={`px-3 py-2 rounded-xl border-2 shadow-lg min-w-[185px] ${border} ${
        data.highlight ? "ring-2 ring-cyan-400" : ""
      }`}
    >
      <Handle type="target" position={Position.Left} className="!bg-slate-400" />
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs font-bold truncate">{data.id}</span>
        <span className="text-[10px] font-bold px-1.5 py-0.5 rounded bg-black/30">{data.criticality}</span>
      </div>
      <div className="mt-1 flex items-center justify-between text-[11px] opacity-85">
        <span>{data.latency_ms.toFixed(1)}ms</span>
        <span>{(data.error_rate * 100).toFixed(1)}% err</span>
      </div>
      {data.shed_load && (
        <div className="mt-1 text-[10px] font-semibold text-amber-300">P2 Load Shedding Active</div>
      )}
      <Handle type="source" position={Position.Right} className="!bg-slate-400" />
    </div>
  );
}

const nodeTypes = { serviceNode: ServiceNodeCard };

export function DependencyGraph({
  nodesData,
  edgesData,
  focusService,
}: {
  nodesData: TopoNode[];
  edgesData: Array<{ id: string; source: string; target: string }>;
  focusService?: string;
}) {
  const nodes: Node[] = useMemo(
    () =>
      nodesData.map((n, idx) => ({
        id: n.id,
        type: "serviceNode",
        position: POSITIONS[n.id] || { x: (idx % 4) * 240, y: Math.floor(idx / 4) * 120 },
        data: { ...n, highlight: focusService === n.id },
      })),
    [nodesData, focusService]
  );

  const edges: Edge[] = useMemo(
    () =>
      edgesData.map((e) => {
        const targetBad = nodesData.find((n) => n.id === e.target && n.status !== "healthy");
        return {
          id: e.id,
          source: e.source,
          target: e.target,
          animated: Boolean(targetBad),
          style: { stroke: targetBad ? "#f43f5e" : "#475569", strokeWidth: targetBad ? 2.5 : 1.5 },
        };
      }),
    [edgesData, nodesData]
  );

  return (
    <div className="h-[370px] w-full rounded-xl overflow-hidden border border-slate-200 dark:border-slate-800 bg-slate-950">
      <ReactFlow nodes={nodes} edges={edges} nodeTypes={nodeTypes} fitView proOptions={{ hideAttribution: true }}>
        <Background color="#1e293b" gap={18} />
        <Controls />
      </ReactFlow>
    </div>
  );
}
