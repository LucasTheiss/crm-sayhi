import type { RefObject } from "react";

// O botão que abriu o diálogo pode sair da tela com ele: a linha excluída, o convite da lista vazia.
// O Radix só devolve o foco a quem ainda existe; sem isto, ele cairia no começo da página.
export function focusAfterClose(event: Event, trigger: RefObject<HTMLElement | null>) {
  if (trigger.current) return;
  event.preventDefault();
  document.querySelector("main")?.focus();
}
