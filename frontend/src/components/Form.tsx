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
import { Field, FieldError, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";

export type FormProps<Values extends FieldValues, Output, Result> = {
  schema: z.ZodType<Output, Values>;
  defaults: DefaultValues<Values>;
  save: UseMutationOptions<Result, Error, Output>;
  submitLabel: string;
  pendingLabel?: string;
  children: ReactNode;
};

export function Form<Values extends FieldValues, Output, Result>({
  schema,
  defaults,
  save,
  submitLabel,
  pendingLabel = "Salvando…",
  children,
}: FormProps<Values, Output, Result>) {
  const queryClient = useQueryClient();
  const mutation = useMutation(save);
  const form = useForm({ resolver: zodResolver(schema), defaultValues: defaults });

  const submit = form.handleSubmit((values) => {
    // Enter segurado envia de novo antes de o botão mudar: seriam dois registros
    if (queryClient.isMutating({ mutationKey: save.mutationKey })) return;
    mutation.mutate(values);
  });

  return (
    <FormProvider {...form}>
      <form noValidate onSubmit={submit}>
        <FieldGroup>
          {children}
          <FieldError>{mutation.error?.message}</FieldError>
          <PendingButton type="submit" pending={mutation.isPending} pendingLabel={pendingLabel}>
            {submitLabel}
          </PendingButton>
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
