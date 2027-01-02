import { MutationCache, QueryCache, QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router";

import App from "@/App";
import { meQuery } from "@/features/users/api";
import { ApiError } from "@/lib/api";
import "@/index.css";

// A sessão acabou: o AppShell vê que não há ninguém e leva ao login.
function onError(error: Error) {
  if (error instanceof ApiError && error.status === 401) {
    queryClient.setQueryData(meQuery.queryKey, null);
  }
}

const queryClient = new QueryClient({
  queryCache: new QueryCache({ onError }),
  mutationCache: new MutationCache({
    onError,
    // devolver a promessa segura o "Salvando…" até a lista nova chegar
    onSuccess: (_data, _variables, _result, { options }, { client }) =>
      options.mutationKey && client.invalidateQueries({ queryKey: options.mutationKey }),
  }),
  defaultOptions: {
    queries: {
      // 20 pessoas no mesmo IP dividem 3.000 pedidos a cada 15 minutos: voltar à aba não repete busca recente
      staleTime: 30_000,
      // só vale repetir o que pode passar sozinho: sem rede ou servidor fora
      retry: (count, error) =>
        error instanceof ApiError && (error.status === 0 || error.status >= 500) && count < 2,
      // o padrão espera a internet voltar, calado; assim o erro aparece, e a busca se refaz quando ela volta
      networkMode: "always",
      refetchOnReconnect: true,
    },
    mutations: { networkMode: "always" },
  },
});

// Voltar depois de sair reabriria, da memória do navegador, a tela com os dados de quem saiu.
window.addEventListener("pageshow", (event) => {
  if (event.persisted) window.location.reload();
});

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <App />
      </BrowserRouter>
    </QueryClientProvider>
  </StrictMode>,
);
