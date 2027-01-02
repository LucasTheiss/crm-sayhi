// No fuso do navegador: 1h30 da manhã em UTC ainda é a véspera no Brasil.
export const formatDate = (iso: string) => new Intl.DateTimeFormat("pt-BR").format(new Date(iso));

// Telefone é texto livre, com ramal, recado ou dois números: o link leva só o primeiro.
export function phoneHref(phone: string) {
  const number = phone.match(/\+?\d[\d\s().-]{6,}/)?.[0].replace(/[^\d+]/g, "");
  return number && `tel:${number}`;
}
