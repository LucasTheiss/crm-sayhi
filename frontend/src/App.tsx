import { Link, Navigate, Route, Routes } from "react-router";

import { AppShell } from "@/components/AppShell";
import { PageHeader } from "@/components/PageHeader";
import { SettingsLayout } from "@/components/SettingsLayout";
import { Button } from "@/components/ui/button";
import { ContactsPage } from "@/features/contacts/ContactsPage";
import { LossReasonsPage } from "@/features/loss_reasons/LossReasonsPage";
import { TagsPage } from "@/features/tags/TagsPage";
import { AccountPage } from "@/features/users/AccountPage";
import { ConfirmEmailPage } from "@/features/users/ConfirmEmailPage";
import { ForgotPasswordPage } from "@/features/users/ForgotPasswordPage";
import { LoginPage } from "@/features/users/LoginPage";
import { ResetPasswordPage } from "@/features/users/ResetPasswordPage";

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/forgot-password" element={<ForgotPasswordPage />} />
      <Route path="/reset-password" element={<ResetPasswordPage />} />
      <Route element={<AppShell />}>
        <Route path="/" element={<Navigate to="/account" replace />} />
        <Route path="/contacts" element={<ContactsPage />} />
        <Route element={<SettingsLayout />}>
          <Route path="/tags" element={<TagsPage />} />
          <Route path="/loss_reasons" element={<LossReasonsPage />} />
        </Route>
        <Route path="/account" element={<AccountPage />} />
        <Route path="/confirm-email" element={<ConfirmEmailPage />} />
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  );
}

function NotFound() {
  return (
    <div className="flex flex-col items-start gap-4">
      <PageHeader
        title="Página não encontrada"
        description="O endereço pode estar errado, ou a página mudou de lugar."
      />
      <Button asChild>
        <Link to="/">Ir para o início</Link>
      </Button>
    </div>
  );
}
