// `next` vem da barra de endereço: um link de golpe não pode levar para fora do CRM depois do login.
// O teste usa o mesmo leitor de URL do navegador, que aceita "/\site.com" e tab no meio.
export function internalPath(next: string | null) {
  try {
    const { origin, pathname, search } = new URL(next ?? "/", "http://crm");
    return origin === "http://crm" && !pathname.startsWith("//") ? pathname + search : "/";
  } catch {
    return "/";
  }
}
