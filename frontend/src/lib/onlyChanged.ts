// Editar manda só os campos em que a pessoa mexeu: mandar tudo desfaria o que um colega salvou
// enquanto a tela estava aberta. `dirtyFields` é o do React Hook Form.
export function onlyChanged(values: object, dirtyFields: object): object {
  return Object.fromEntries(Object.entries(values).filter(([field]) => field in dirtyFields));
}
