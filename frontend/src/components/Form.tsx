import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, type UseMutationOptions, useQueryClient } from "@tanstack/react-query";
import { type ComponentProps, type ReactNode, useId } from "react";
import {
  type DefaultValues,
  type FieldValues,
  FormProvider,
  type Path,
  useForm,
  useFormContext,
} from "react-hook-form";
import type { z } from "zod";

import { PendingButton } from "@/components/PendingButton";
import { Button } from "@/components/ui/button";
import { Field, FieldError, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input, NativeSelect } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { onlyChanged } from "@/lib/onlyChanged";

export type FormProps<Values extends FieldValues, Output extends object, Result> = {
  schema: z.ZodType<Output, Values>;
  defaults: DefaultValues<Values>;
  record?: DefaultValues<Values>; // editar: parte dele, e manda só o que mudou
  save: UseMutationOptions<Result, Error, Output>;
  onDone?: (result: Result) => void;
  close?: () => void; // dentro de diálogo: mostra "Cancelar" e fecha ao gravar
  submitLabel: string;
  pendingLabel?: string;
  children: ReactNode;
};

export function Form<Values extends FieldValues, Output extends object, Result>({
  schema,
  defaults,
  record,
  save,
  onDone,
  close,
  submitLabel,
  pendingLabel = "Salvando…",
  children,
}: FormProps<Values, Output, Result>) {
  const queryClient = useQueryClient();
  const mutation = useMutation(save);
  const form = useForm({ resolver: zodResolver(schema), defaultValues: record ?? defaults });
  const { dirtyFields } = form.formState; // só é acompanhado se for lido aqui, fora do envio

  const submit = form.handleSubmit((values) => {
    // Enter segurado envia de novo antes de o botão mudar: seriam dois registros
    if (queryClient.isMutating({ mutationKey: save.mutationKey })) return;
    const body = record ? onlyChanged(values, dirtyFields) : values;
    if (Object.keys(body).length === 0) return close?.();
    mutation.mutate(body as Output, {
      onSuccess: (result) => {
        close?.();
        onDone?.(result);
      },
    });
  });

  return (
    <FormProvider {...form}>
      <form noValidate onSubmit={submit}>
        <FieldGroup>
          {children}
          <FieldError>{mutation.error?.message}</FieldError>
          <div className="flex justify-end gap-2">
            {close && (
              <Button variant="outline" type="button" onClick={close}>
                Cancelar
              </Button>
            )}
            <PendingButton
              type="submit"
              className="only:flex-1"
              pending={mutation.isPending}
              pendingLabel={pendingLabel}
            >
              {submitLabel}
            </PendingButton>
          </div>
        </FieldGroup>
      </form>
    </FormProvider>
  );
}

type TextFieldProps<T extends FieldValues> = Omit<ComponentProps<typeof Input>, "name"> & {
  name: Path<T>;
  label: string;
};

export function TextField<T extends FieldValues>({ name, label, ...input }: TextFieldProps<T>) {
  const id = useId();
  const { register, getFieldState, formState } = useFormContext<T>();
  const { error } = getFieldState(name, formState);

  return (
    <Field data-invalid={!!error}>
      <FieldLabel htmlFor={id}>{label}</FieldLabel>
      <Input
        id={id}
        aria-invalid={!!error}
        aria-describedby={error && `${id}-error`}
        {...input}
        {...register(name)}
      />
      <FieldError id={`${id}-error`}>{error?.message}</FieldError>
    </Field>
  );
}

type SelectFieldProps<T extends FieldValues> = Omit<ComponentProps<typeof NativeSelect>, "name"> & {
  name: Path<T>;
  label: string;
  valueAsNumber?: boolean; // a opção é um id
};

// As opções vão em `children`. Sem elas, ainda estão chegando: o lugar do campo fica em cinza.
export function SelectField<T extends FieldValues>({
  name,
  label,
  valueAsNumber,
  children,
  ...select
}: SelectFieldProps<T>) {
  const id = useId();
  const { register, getFieldState, formState } = useFormContext<T>();
  const { error } = getFieldState(name, formState);

  return (
    <Field data-invalid={!!error}>
      <FieldLabel htmlFor={id}>{label}</FieldLabel>
      {children ? (
        <NativeSelect
          id={id}
          aria-invalid={!!error}
          aria-describedby={error && `${id}-error`}
          {...select}
          {...register(name, { valueAsNumber })}
        >
          {children}
        </NativeSelect>
      ) : (
        <Skeleton className="h-9 pointer-coarse:h-11" />
      )}
      <FieldError id={`${id}-error`}>{error?.message}</FieldError>
    </Field>
  );
}
