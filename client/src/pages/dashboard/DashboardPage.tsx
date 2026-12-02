import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { api, toCurrency, toDate } from "../../shared/api/client";
import { StatCard } from "../../shared/ui/StatCard";

export function DashboardPage() {
  const summary = useQuery({
    queryKey: ["dashboard", "today"],
    queryFn: () => api<{ date: string; income: string; expenses: string; schedule: Array<{ id: number; starts_at: string; ends_at: string; teacher: string; status: string }> }>("/dashboard/today"),
    refetchInterval: 60_000,
  });
  return <div className="space-y-6">
    <header><h1 className="text-2xl font-bold text-ink">Панель</h1><p className="mt-1 text-sm text-slate-500">Сегодня{summary.data ? ` · ${toDate(summary.data.date)}` : ""}</p></header>
    {summary.isError ? <div role="alert" className="flex items-center justify-between border border-red-200 bg-red-50 p-4 text-coral">Не удалось загрузить сводку.<button className="btn-secondary" onClick={() => summary.refetch()}>Повторить</button></div> : <div className="grid grid-cols-2 gap-5" aria-busy={summary.isLoading}>
      <StatCard label="Доходы" value={summary.isLoading ? "Загрузка..." : toCurrency(summary.data?.income ?? 0)} />
      <StatCard label="Расходы" value={summary.isLoading ? "Загрузка..." : toCurrency(summary.data?.expenses ?? 0)} />
    </div>}
    <section className="panel overflow-hidden">
      <header className="flex items-center justify-between border-b border-slate-100 px-5 py-4"><h2 className="font-bold text-ink">Расписание на сегодня</h2><Link className="text-sm font-semibold text-mint" to="/schedule">Открыть расписание</Link></header>
      {summary.isLoading ? <p className="p-5 text-sm text-slate-500">Загрузка...</p> : summary.isError ? <p className="p-5 text-sm text-coral">Не удалось загрузить расписание</p> : !summary.data?.schedule.length ? <p className="p-5 text-sm text-slate-500">Сегодня занятий нет</p> : <table className="w-full"><thead><tr><th className="th">Время</th><th className="th">Преподаватель</th><th className="th">Статус</th></tr></thead><tbody>
        {summary.data.schedule.map((event) => <tr key={event.id}><td className="td">{event.starts_at.slice(11, 16)}–{event.ends_at.slice(11, 16)}</td><td className="td font-semibold">{event.teacher}</td><td className="td">{{ scheduled: "Запланировано", completed: "Проведено", cancelled: "Отменено" }[event.status] ?? event.status}</td></tr>)}
      </tbody></table>}
    </section>
  </div>;
}
