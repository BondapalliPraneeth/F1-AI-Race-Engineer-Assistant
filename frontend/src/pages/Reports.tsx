import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Download } from "lucide-react";
import { api } from "../lib/api";
import { useSession } from "../lib/session";
import { Async, Badge, Button, Card, Empty, ErrorState, PageHeader } from "../components/ui";

export default function Reports() {
  const { sessionId } = useSession();
  const qc = useQueryClient();
  const [title, setTitle] = useState("");
  const list = useQuery({
    queryKey: ["reports", sessionId], queryFn: () => api.reports(sessionId ?? undefined), enabled: sessionId !== null,
    refetchInterval: (q) => (q.state.data?.items.some((r) => r.status === "pending") ? 2000 : false),
  });
  const create = useMutation({
    mutationFn: () => api.createReport({ session_id: sessionId!, title: title || undefined }),
    onSuccess: () => { setTitle(""); qc.invalidateQueries({ queryKey: ["reports"] }); },
  });
  if (sessionId === null) return <Empty>Select a session first.</Empty>;
  return (
    <>
      <PageHeader title="Race reports" sub="Generate a PDF with fastest laps, pace, tyres, weather, strategy and a methodology page, all from stored data." />
      <Card title="New report">
        <div className="flex flex-wrap items-end gap-3">
          <label className="flex flex-col gap-1 text-xs uppercase tracking-widest text-pit-mute">Title (optional)<input aria-label="Report title" value={title} onChange={(e) => setTitle(e.target.value)} className="w-72" /></label>
          <Button disabled={create.isPending} onClick={() => create.mutate()}>{create.isPending ? "Queuing…" : "Generate PDF report"}</Button>
        </div>
        {create.error && <div className="mt-3"><ErrorState error={create.error} /></div>}
      </Card>
      <div className="mt-6">
        <Async q={list}>{(d) => d.items.length === 0 ? <Empty>No reports for this session yet.</Empty> : (
          <Card title="Reports">
            <ul className="divide-y divide-pit-line text-sm">
              {d.items.map((r) => (
                <li key={r.id} className="flex items-center justify-between gap-3 py-2">
                  <div><div>{r.title}</div><div className="text-xs text-pit-mute">{r.created_at ?? ""}</div></div>
                  <div className="flex items-center gap-3">
                    <Badge tone={r.status === "ready" ? "green" : r.status === "failed" ? "red" : "amber"}>{r.status}</Badge>
                    {r.status === "failed" && r.error && <span className="text-xs text-pit-red">{r.error}</span>}
                    {r.status === "expired" && <span className="text-xs text-pit-mute">File no longer on the server. Generate it again.</span>}
                    {r.status === "ready" && <a className="inline-flex items-center gap-1 text-pit-red hover:underline" href={api.reportUrl(r.id)} download><Download className="h-4 w-4" /> PDF</a>}
                  </div>
                </li>
              ))}
            </ul>
          </Card>
        )}</Async>
      </div>
    </>
  );
}
