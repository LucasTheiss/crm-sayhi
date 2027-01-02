import { useQuery, type UseQueryResult } from "@tanstack/react-query";
import { type ReactNode, startTransition, useEffect, useState } from "react";
import { useSearchParams } from "react-router";

import { ConfirmDelete } from "@/components/ConfirmDelete";
import { DataTable } from "@/components/DataTable";
import { SelectField, TextField } from "@/components/Form";
import { FormDialog } from "@/components/FormDialog";
import { PageHeader } from "@/components/PageHeader";
import { Pagination } from "@/components/Pagination";
import { RowButton } from "@/components/RowButton";
import { Button } from "@/components/ui/button";
import { FieldError } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { type Contact, contactInput, type ContactInput, contacts } from "@/features/contacts/api";
import { meQuery, type User, users } from "@/features/users/api";
import { formatDate, phoneHref } from "@/lib/format";

const userLabel = ({ name, is_active }: User) => (is_active ? name : `${name} (desativado)`);

export function ContactsPage() {
  const [params, setParams] = useSearchParams();
  const search = params.get("search") ?? "";
  const { data: me } = useQuery(meQuery);
  const people = useQuery(users.list);
  const page = useQuery(contacts.page({ search, offset: params.get("offset") ?? "0" }));
  // sem os nomes dos responsáveis a tabela não está pronta: a espera e o erro deles são os dela
  const query = people.data ? page : (people as UseQueryResult<never[]>);

  return (
    <>
      <PageHeader title="Contatos">
        <ContactDialog
          trigger={<Button>Novo contato</Button>}
          // o novo está no topo da lista inteira, e não na página ou na busca em que a pessoa estava
          onDone={() => setParams({}, { replace: true })}
        />
      </PageHeader>
      <SearchField />
      <Pagination query={query}>
        <DataTable
          query={query}
          className="min-w-5xl"
          columns={[
            { header: "Nome", cell: ({ name }) => name },
            {
              header: "Telefone",
              className: "w-44",
              cell: ({ phone }) => <CellLink href={phoneHref(phone)}>{phone}</CellLink>,
            },
            {
              header: "E-mail",
              cell: ({ email }) => <CellLink href={email && `mailto:${email}`}>{email}</CellLink>,
            },
            {
              header: "Responsável",
              className: "w-44",
              cell: ({ responsible_user_id }) => {
                const user = people.data?.find(({ id }) => id === responsible_user_id);
                return user && userLabel(user);
              },
            },
            { header: "Criado em", className: "w-28", cell: ({ created_at }) => formatDate(created_at) },
          ]}
          actions={(contact) => (
            <>
              <ContactDialog contact={contact} trigger={<RowButton verb="Editar" name={contact.name} />} />
              {me?.role === "admin" && (
                <ConfirmDelete
                  name={contact.name}
                  consequence="As tarefas e o histórico do contato são apagados junto. Não dá para desfazer."
                  submitLabel="Excluir contato"
                  remove={contacts.remove(contact.id)}
                />
              )}
            </>
          )}
          empty={
            search
              ? {
                  title: "Nenhum contato encontrado",
                  description: "Confira a escrita, ou busque só uma parte do nome, do telefone ou do e-mail.",
                  action: (
                    <Button
                      variant="outline"
                      onClick={() => {
                        setParams({});
                        document.querySelector("main")?.focus(); // o botão sai da tela com o aviso
                      }}
                    >
                      Limpar busca
                    </Button>
                  ),
                }
              : {
                  title: "Nenhum contato ainda",
                  description: "Cadastre a primeira pessoa que a equipe atende.",
                  action: <ContactDialog trigger={<Button variant="outline">Novo contato</Button>} />,
                }
          }
        />
      </Pagination>
    </>
  );
}

// O texto vai para o endereço 300 ms depois da última tecla, e volta dele com Voltar e Avançar.
function SearchField() {
  const [params, setParams] = useSearchParams();
  const search = params.get("search") ?? "";
  const [typed, setTyped] = useState<string>(); // o que ainda não está no endereço

  useEffect(() => {
    if (typed === undefined) return;
    const timer = setTimeout(() => {
      // o roteador muda o endereço numa transição: fora dela, o campo voltaria por um instante ao
      // texto antigo, e a letra digitada ali se perderia
      startTransition(() => {
        // de uma busca para outra, troca o endereço: Voltar sai da busca, e não de cada palavra dela
        if (typed !== search) setParams(typed ? { search: typed } : {}, { replace: !!typed && !!search });
        setTyped(undefined);
      });
    }, 300);
    return () => clearTimeout(timer);
  }, [typed, search, setParams]);

  return (
    <Input
      type="search"
      aria-label="Buscar por nome, telefone ou e-mail"
      placeholder="Buscar por nome, telefone ou e-mail"
      maxLength={100}
      className="sm:max-w-sm [&::-webkit-search-cancel-button]:grayscale" // o X do navegador é azul
      value={typed ?? search}
      onChange={({ target }) => setTyped(target.value)}
    />
  );
}

function CellLink({ href, children }: { href?: string; children: string }) {
  if (!href) return children;
  return (
    <a
      href={href}
      className="rounded-sm py-1 underline decoration-input underline-offset-4 outline-none hover:decoration-foreground focus-visible:ring-2 focus-visible:ring-ring pointer-coarse:py-3.5"
    >
      {children}
    </a>
  );
}

type ContactDialogProps = { contact?: Contact; trigger: ReactNode; onDone?: () => void };

function ContactDialog({ contact, trigger, onDone }: ContactDialogProps) {
  return (
    <FormDialog
      trigger={trigger}
      title={contact ? "Editar contato" : "Novo contato"}
      schema={contactInput}
      record={contact}
      defaults={{ name: "", phone: "", email: "" }}
      save={contacts.save(contact?.id)}
      onDone={onDone}
      submitLabel="Salvar contato"
    >
      <TextField<ContactInput> name="name" label="Nome" />
      <TextField<ContactInput> name="phone" label="Telefone" type="tel" />
      <TextField<ContactInput> name="email" label="E-mail" type="email" />
      <ResponsibleField saved={contact?.responsible_user_id} />
    </FormDialog>
  );
}

// Só quem está ativo é oferecido. Quem saiu aparece no contato que ainda é dele.
function ResponsibleField({ saved }: { saved?: number }) {
  const { data: me } = useQuery(meQuery);
  const people = useQuery(users.list);

  if (people.isError && !people.data) return <FieldError>{people.error.message}</FieldError>;
  return (
    <SelectField<ContactInput>
      name="responsible_user_id"
      label="Responsável"
      valueAsNumber
      defaultValue={me?.company_id ? me.id : ""}
    >
      {me && people.data && (
        <>
          {!me.company_id && <option value="">Escolha…</option>}
          {people.data
            .filter(({ id, is_active }) => is_active || id === saved)
            .map((user) => (
              <option key={user.id} value={user.id}>
                {userLabel(user)}
              </option>
            ))}
        </>
      )}
    </SelectField>
  );
}
