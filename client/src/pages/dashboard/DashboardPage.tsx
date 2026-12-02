import { useQuery } from "@tanstack/react-query";
import { api, toCurrency, toDate } from "../../shared/api/client";
import { StatCard } from "../../shared/ui/StatCard";

export function DashboardPage() {
  const summary = useQuery({
    queryKey: ["dashboard", "today"],
    queryFn: () => api<{ date: string; income: string; expenses: string }>("/dashboard/today"),
    refetchInterval: 60_000,
  });
  return <div className="space-y-6">
    <header><h1 className="text-2xl font-bold text-ink">Панель</h1><p className="mt-1 text-sm text-slate-500">Сегодня{summary.data ? ` · ${toDate(summary.data.date)}` : ""}</p></header>
    {summary.isError ? <div role="alert" className="flex items-center justify-between border border-red-200 bg-red-50 p-4 text-coral">Не удалось загрузить сводку.<button className="btn-secondary" onClick={() => summary.refetch()}>Повторить</button></div> : <div className="grid grid-cols-2 gap-5" aria-busy={summary.isLoading}>
      <StatCard label="Доходы" value={summary.isLoading ? "Загрузка..." : toCurrency(summary.data?.income ?? 0)} />
      <StatCard label="Расходы" value={summary.isLoading ? "Загрузка..." : toCurrency(summary.data?.expenses ?? 0)} />
    </div>}
  </div>;
}
