import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate, useParams } from "react-router-dom";
import { Pause, Play, Ticket, Trash2, X, XCircle } from "lucide-react";

import { membershipService } from "../../shared/api/membershipService";
import { participantService } from "../../shared/api/participantService";
import { toCurrency, toDate } from "../../shared/api/client";
import { visitService } from "../../shared/api/visitService";
import { MembershipForm } from "../../shared/ui/Forms";
import { Modal } from "../../shared/ui/Modal";
import { StatCard } from "../../shared/ui/StatCard";
import { StatusBadge } from "../../shared/ui/StatusBadge";

export function ParticipantCardPage() {
  const id = Number(useParams().id);
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [modal, setModal] = useState<"membership" | null>(null);
  const [membershipError, setMembershipError] = useState<string | null>(null);
  const [confirmCancel, setConfirmCancel] = useState(false);
  const participant = useQuery({ queryKey: ["participant", id], queryFn: () => participantService.get(id) });
  const memberships = useQuery({ queryKey: ["memberships"], queryFn: () => membershipService.list("all") });
  const visits = useQuery({ queryKey: ["visits", id], queryFn: () => visitService.byParticipant(id) });
  const participantMemberships = memberships.data?.filter((membership) => membership.participant_id === id) ?? [];
  const current = participantMemberships.find((membership) => membership.is_currently_active) ?? participantMemberships[0];
  const activeMembership = participantMemberships.find((membership) => membership.is_currently_active);
  const statusMutation = useMutation({
    mutationFn: ({ action, membershipId }: { action: "freeze" | "unfreeze" | "cancel"; membershipId: number }) =>
      action === "freeze" ? membershipService.freeze(membershipId) : action === "unfreeze" ? membershipService.unfreeze(membershipId) : membershipService.cancel(membershipId),
    onMutate: () => {
      setMembershipError(null);
    },
    onSuccess: (updated) => {
      setConfirmCancel(false);
      queryClient.setQueriesData({ queryKey: ["memberships"] }, (old: unknown) => {
        if (!Array.isArray(old)) return old;
        return old.map((membership) => (membership.id === updated.id ? updated : membership));
      });
      queryClient.invalidateQueries({ queryKey: ["memberships"] });
      queryClient.invalidateQueries({ queryKey: ["participant", id] });
      queryClient.invalidateQueries({ queryKey: ["dashboard"] });
    },
    onError: (error) => {
      setMembershipError(error instanceof Error ? error.message : "Не удалось изменить статус абонемента");
    },
  });
  const cancelVisit = useMutation({ mutationFn: visitService.cancel, onSuccess: () => queryClient.invalidateQueries() });
  const removeParticipant = useMutation({
    mutationFn: () => participantService.remove(id),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["participants"] });
      navigate("/participants");
    },
  });

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-ink">{participant.data?.full_name ?? "Карточка участника"}</h1>
          <p className="mt-1 text-sm text-slate-500">{participant.data?.phone} {participant.data?.comment ? ` / ${participant.data.comment}` : ""}</p>
        </div>
        <div className="flex items-center gap-3">
        <button className="btn-primary" onClick={() => setModal("membership")}>
          <Ticket size={18} /> {activeMembership ? "Редактировать абонемент" : "Создать абонемент"}
        </button>
        <Link className="btn-secondary h-10 w-10 px-0" to="/participants" aria-label="Вернуться к участникам" title="Вернуться к участникам"><X size={20} /></Link>
        </div>
      </div>

      <div className="grid grid-cols-4 gap-4">
        <StatCard label="Текущий статус" value={<StatusBadge status={current?.status} />} />
        <StatCard label="Остаток занятий" value={current ? `${current.remaining_lessons} / ${current.total_lessons}` : "—"} />
        <StatCard label="Дата окончания" value={current ? toDate(current.end_date) : "—"} />
        <StatCard label="Стоимость" value={current ? toCurrency(current.price) : "—"} />
      </div>

      {current ? (
        <section className="panel p-5">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="font-bold text-ink">{current.is_currently_active ? "Текущий активный абонемент" : "Последний абонемент"}</h2>
              <p className="mt-1 text-sm text-slate-500">{current.membership_type?.name}, {toDate(current.start_date)} - {toDate(current.end_date)}</p>
              <div className="mt-3 grid grid-cols-4 gap-3 text-sm">
                <Info label="Осталось" value={`${current.remaining_lessons} из ${current.total_lessons}`} />
                <Info label="Стоимость" value={`${toCurrency(current.price)} · ${current.payment_method === "card" ? "картой" : "наличными"}`} />
                <Info label="Выплата / занятие" value={toCurrency(current.teacher_lesson_rate)} />
                <Info label="Выплата всего" value={toCurrency(Number(current.teacher_lesson_rate) * current.total_lessons)} />
              </div>
            </div>
            <div className="flex gap-2">
              {current.status === "frozen" ? (
                <button className="btn-secondary" disabled={statusMutation.isPending} onClick={() => statusMutation.mutate({ action: "unfreeze", membershipId: current.id })}><Play size={18} /> Разморозить</button>
              ) : current.status === "active" ? (
                <button className="btn-secondary" disabled={statusMutation.isPending} onClick={() => statusMutation.mutate({ action: "freeze", membershipId: current.id })}><Pause size={18} /> Заморозить</button>
              ) : null}
              {current.status !== "cancelled" ? (
                <button className="btn-danger" disabled={statusMutation.isPending} onClick={() => setConfirmCancel(true)}>
                  <XCircle size={18} /> {statusMutation.isPending ? "Отмена..." : "Отменить абонемент"}
                </button>
              ) : null}
            </div>
          </div>
          {confirmCancel ? (
            <div className="mt-4 rounded-md border border-coral/30 bg-coral/10 p-3">
              <div className="text-sm font-semibold text-ink">Отменить этот абонемент?</div>
              <div className="mt-1 text-xs text-slate-500">
                {current.membership_type?.name ?? `Абонемент #${current.id}`} · {current.remaining_lessons} из {current.total_lessons} занятий осталось
              </div>
              <div className="mt-3 flex gap-2">
                <button className="btn-danger" disabled={statusMutation.isPending} onClick={() => statusMutation.mutate({ action: "cancel", membershipId: current.id })}>
                  <XCircle size={18} /> Да, отменить
                </button>
                <button className="btn-secondary" disabled={statusMutation.isPending} onClick={() => setConfirmCancel(false)}>
                  Не отменять
                </button>
              </div>
            </div>
          ) : null}
          {membershipError ? <div className="mt-4 rounded-md border border-red-100 bg-red-50 px-3 py-2 text-sm text-coral">{membershipError}</div> : null}
        </section>
      ) : null}

      <div className="grid grid-cols-2 gap-6">
        <section className="panel overflow-hidden">
          <SectionTitle title="История абонементов" />
          <table className="w-full">
            <thead><tr><th className="th">Тип</th><th className="th">Период</th><th className="th">Остаток</th><th className="th">Статус</th></tr></thead>
            <tbody>
              {participantMemberships.map((membership) => (
                <tr key={membership.id}>
                  <td className="td">{membership.membership_type?.name}</td>
                  <td className="td">{toDate(membership.start_date)} - {toDate(membership.end_date)}</td>
                  <td className="td">{membership.remaining_lessons}</td>
                  <td className="td"><StatusBadge status={membership.status} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
        <section className="panel overflow-hidden">
          <SectionTitle title="История посещений" />
          <table className="w-full">
            <thead><tr><th className="th">Дата</th><th className="th">Участник</th><th className="th">Абонемент</th><th className="th">Преподаватель</th><th className="th">Статус</th><th className="th"></th></tr></thead>
            <tbody>
              {visits.data?.map((visit) => (
                <tr key={visit.id}>
                  <td className="td">{toDate(visit.visit_date)}</td>
                  <td className="td">{participant.data?.full_name}</td>
                  <td className="td">{visit.membership_type?.name ?? "—"}</td>
                  <td className="td">{visit.teacher?.full_name ?? "—"}</td>
                  <td className="td">{visit.is_cancelled ? "Возвращено" : "Активно"}</td>
                  <td className="td">
                    {!visit.is_cancelled ? (
                      <button
                        className="font-semibold text-coral"
                        onClick={() => {
                          if (window.confirm("Вы уверены, что хотите вернуть занятие?")) {
                            cancelVisit.mutate(visit.id);
                          }
                        }}
                      >
                        Вернуть занятие
                      </button>
                    ) : null}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      </div>

      <div className="border-t border-slate-200 pt-5">
        <button className="btn-danger" disabled={removeParticipant.isPending || !participant.data} onClick={() => {
          if (window.confirm("Удалить участника из списка? Данные, абонементы и история останутся в базе.")) removeParticipant.mutate();
        }}><Trash2 size={18} /> {removeParticipant.isPending ? "Удаление..." : "Удалить участника"}</button>
        {removeParticipant.isError ? <p role="alert" className="mt-3 text-sm text-coral">{removeParticipant.error instanceof Error ? removeParticipant.error.message : "Не удалось удалить участника"}</p> : null}
      </div>
      <Modal title={activeMembership ? "Редактировать абонемент" : "Создать абонемент"} open={modal === "membership"} onClose={() => setModal(null)}>
        <MembershipForm participantId={id} membership={activeMembership} onDone={() => setModal(null)} />
      </Modal>
    </div>
  );
}

function SectionTitle({ title }: { title: string }) {
  return <div className="border-b border-slate-100 px-5 py-4 font-bold text-ink">{title}</div>;
}

function Info({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-md bg-slate-50 p-3">
      <div className="text-xs font-semibold uppercase text-slate-400">{label}</div>
      <div className="mt-1 font-bold text-ink">{value}</div>
    </div>
  );
}
