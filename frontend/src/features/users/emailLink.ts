import { useLocation } from "react-router";

// O token do link de e-mail vem depois do `#`, que o navegador não manda ao servidor.
export function useLinkToken() {
  return new URLSearchParams(useLocation().hash.slice(1)).get("token");
}

// O botão usado sai da tela com o formulário: o foco vai para o resultado, e o leitor de tela o lê.
export function focusResult(node: HTMLElement | null) {
  node?.focus();
}
