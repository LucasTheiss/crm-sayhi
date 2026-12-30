import { useQuery } from "@tanstack/react-query";
import { Link, Navigate, useLocation, useSearchParams } from "react-router";

import { Form, TextField } from "@/components/Form";
import { Button } from "@/components/ui/button";
import { login, loginInput, type LoginInput, meQuery } from "@/features/users/api";
import { AuthPage } from "@/features/users/AuthPage";
import { internalPath } from "@/lib/internalPath";

export function LoginPage() {
  const { data: me } = useQuery(meQuery);
  const [params] = useSearchParams();
  const { hash } = useLocation();

  if (me) return <Navigate to={internalPath(params.get("next")) + hash} replace />;
  return (
    <AuthPage
      title="Entrar"
      description={params.has("next") && "Entre para continuar de onde parou."}
    >
      <Form
        schema={loginInput}
        defaults={{ email: "", password: "" }}
        save={login}
        submitLabel="Entrar"
        pendingLabel="Entrando…"
      >
        <TextField<LoginInput> name="email" label="E-mail" type="email" autoComplete="username" autoFocus />
        <TextField<LoginInput> name="password" label="Senha" type="password" autoComplete="current-password" />
      </Form>
      <Button variant="link" asChild>
        <Link to="/forgot-password">Esqueci minha senha</Link>
      </Button>
    </AuthPage>
  );
}
