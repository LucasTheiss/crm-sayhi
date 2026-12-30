import { useState } from "react";
import { Link } from "react-router";

import { Form, TextField } from "@/components/Form";
import { Button } from "@/components/ui/button";
import { forgotPassword, forgotPasswordInput, type ForgotPasswordInput } from "@/features/users/api";
import { AuthPage } from "@/features/users/AuthPage";
import { focusResult } from "@/features/users/emailLink";

export function ForgotPasswordPage() {
  const [sent, setSent] = useState<string>();

  return (
    <AuthPage
      title="Criar nova senha"
      description={!sent && "Informe o e-mail da sua conta. O link para criar a senha chega por ele."}
    >
      {sent ? (
        <p ref={focusResult} tabIndex={-1} className="outline-none">
          {sent}. Ele vale por 1 hora. Se não chegar, confira o spam.
        </p>
      ) : (
        <Form
          schema={forgotPasswordInput}
          defaults={{ email: "" }}
          save={forgotPassword}
          onDone={({ detail }) => setSent(detail)}
          submitLabel="Enviar link"
          pendingLabel="Enviando…"
        >
          <TextField<ForgotPasswordInput> name="email" label="E-mail" type="email" autoComplete="username" autoFocus />
        </Form>
      )}
      <Button variant="link" asChild>
        <Link to="/login">Voltar para o login</Link>
      </Button>
    </AuthPage>
  );
}
