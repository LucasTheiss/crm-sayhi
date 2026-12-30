import { useState } from "react";
import { Link } from "react-router";

import { Form, TextField } from "@/components/Form";
import { Button } from "@/components/ui/button";
import { resetPassword, resetPasswordInput, type ResetPasswordInput } from "@/features/users/api";
import { AuthPage } from "@/features/users/AuthPage";
import { focusResult, useLinkToken } from "@/features/users/emailLink";

export function ResetPasswordPage() {
  const token = useLinkToken();
  const [done, setDone] = useState(false);

  if (done) {
    return (
      <AuthPage title="Senha trocada">
        <p ref={focusResult} tabIndex={-1} className="outline-none">
          Entre com a senha nova. Quem estava com a sua conta aberta em outro aparelho precisa entrar de novo.
        </p>
        <Button asChild>
          <Link to="/login">Entrar</Link>
        </Button>
      </AuthPage>
    );
  }
  return (
    <AuthPage
      title="Criar nova senha"
      description={
        token
          ? "Use pelo menos 8 caracteres."
          : "Este link está incompleto. Abra de novo o link do e-mail, ou peça outro."
      }
    >
      {token && (
        <Form
          schema={resetPasswordInput}
          defaults={{ password: "", repeat: "" }}
          save={resetPassword(token)}
          onDone={() => setDone(true)}
          submitLabel="Salvar senha"
        >
          <TextField<ResetPasswordInput> name="password" label="Senha nova" type="password" autoComplete="new-password" autoFocus />
          <TextField<ResetPasswordInput> name="repeat" label="Repita a senha nova" type="password" autoComplete="new-password" />
        </Form>
      )}
      <Button variant={token ? "link" : "default"} asChild>
        <Link to="/forgot-password">Pedir outro link</Link>
      </Button>
    </AuthPage>
  );
}
