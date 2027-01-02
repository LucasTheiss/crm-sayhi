import { useQuery } from "@tanstack/react-query";
import type { ReactNode } from "react";

import { ConfirmDelete } from "@/components/ConfirmDelete";
import { DataTable } from "@/components/DataTable";
import { TextField } from "@/components/Form";
import { FormDialog } from "@/components/FormDialog";
import { PageHeader } from "@/components/PageHeader";
import { RowButton } from "@/components/RowButton";
import { Button } from "@/components/ui/button";
import {
  type LossReason,
  lossReasonInput,
  type LossReasonInput,
  lossReasons,
} from "@/features/loss_reasons/api";

export function LossReasonsPage() {
  return (
    <>
      <PageHeader title="Motivos de perda" description="O vendedor escolhe um quando perde o lead.">
        <LossReasonDialog trigger={<Button>Novo motivo</Button>} />
      </PageHeader>
      <DataTable
        query={useQuery(lossReasons.list)}
        columns={[{ header: "Nome", cell: ({ name }) => name }]}
        actions={(reason) => (
          <>
            <LossReasonDialog reason={reason} trigger={<RowButton verb="Editar" name={reason.name} />} />
            <ConfirmDelete
              name={reason.name}
              consequence="Ele deixa de aparecer ao marcar um lead como perdido. Não dá para desfazer."
              submitLabel="Excluir motivo"
              remove={lossReasons.remove(reason.id)}
            />
          </>
        )}
        empty={{
          title: "Nenhum motivo de perda ainda",
          description: "Cadastre motivos como “Preço” ou “Concorrente” para saber por que os leads se perdem.",
          action: <LossReasonDialog trigger={<Button variant="outline">Novo motivo</Button>} />,
        }}
      />
    </>
  );
}

function LossReasonDialog({ reason, trigger }: { reason?: LossReason; trigger: ReactNode }) {
  return (
    <FormDialog
      trigger={trigger}
      title={reason ? "Editar motivo de perda" : "Novo motivo de perda"}
      schema={lossReasonInput}
      record={reason}
      defaults={{ name: "" }}
      save={lossReasons.save(reason?.id)}
      submitLabel="Salvar motivo"
    >
      <TextField<LossReasonInput> name="name" label="Nome" />
    </FormDialog>
  );
}
