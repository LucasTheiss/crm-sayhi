# Setup do frontend (uma vez só)

Use Node 22, como o CI. Num Node mais antigo o `npm` avisa `EBADENGINE` e segue: conte isso no resumo. Rode os comandos em `frontend/`.

1. Alias `@/`. Em `tsconfig.json`, na raiz do objeto: `"compilerOptions": { "paths": { "@/*": ["./src/*"] } }`. Em `tsconfig.app.json`, dentro de `compilerOptions`: `"paths": { "@/*": ["./src/*"] }`.

2. `vite.config.ts`, com o proxy que dispensa CORS em desenvolvimento:

   ```ts
   export default defineConfig({
     plugins: [react(), tailwindcss()],
     resolve: { alias: { "@": "/src" } },
     server: {
       proxy: {
         "/api": {
           target: "http://localhost:8001",
           rewrite: (path) => path.replace(/^\/api/, ""),
         },
       },
     },
   });
   ```

3. shadcn e dependências já decididas em `docs/decisions.md`:

   ```bash
   npx shadcn@latest init -t vite -b radix -p nova --no-monorepo --no-rtl --no-pointer -y
   npx shadcn@latest add input field table dialog -y
   npm i @hookform/resolvers react-router
   ```

4. `src/lib/api.ts`:

   ```ts
   import { z } from "zod";

   export class ApiError extends Error {
     status: number;

     constructor(status: number, message: string) {
       super(message);
       this.status = status;
     }
   }

   // HTTPException manda `detail` em texto; o 422 manda uma lista
   const errorBody = z.object({
     detail: z.union([z.string(), z.array(z.object({ msg: z.string() }))]),
   });

   // rota sem corpo (DELETE): api(z.void(), path, { method: "DELETE" })
   export async function api<T>(
     schema: z.ZodType<T>,
     path: string,
     { method = "GET", body }: { method?: string; body?: unknown } = {},
   ): Promise<T> {
     const token = localStorage.getItem("token");
     const response = await fetch(`/api${path}`, {
       method,
       headers: {
         "Content-Type": "application/json",
         ...(token && { Authorization: `Bearer ${token}` }),
       },
       body: JSON.stringify(body),
     });
     const data: unknown = await response.json().catch(() => undefined);
     if (!response.ok) {
       const detail = errorBody.safeParse(data).data?.detail;
       const message = typeof detail === "string" ? detail : detail?.[0]?.msg;
       throw new ApiError(response.status, message ?? "Não foi possível falar com o servidor");
     }
     return schema.parse(data);
   }
   ```

5. `QueryClient` em `src/main.tsx`:

   ```tsx
   const isClientError = (error: Error) => error instanceof ApiError && error.status < 500;

   const queryClient = new QueryClient({
     queryCache: new QueryCache({
       onError: (error) => {
         if (error instanceof ApiError && error.status === 401) {
           localStorage.removeItem("token");
           window.location.assign("/login");
         }
       },
     }),
     // repetir um 4xx não muda a resposta
     defaultOptions: { queries: { retry: (count, error) => !isClientError(error) && count < 3 } },
   });
   ```

6. `src/App.tsx` com `BrowserRouter`, `Routes` e `Route` de `react-router`.

7. Tela `/login`, em `features/users/`: `POST /users/login`, grava `access_token` como `token` no `localStorage` (confirme antes: a escolha está em `docs/decisions.md`, Em aberto, e muda também o `api.ts`), chama `queryClient.clear()` (senão aparecem dados do usuário anterior) e vai para a tela pedida. No mesmo `api.ts`, `meQuery` (`GET /users/me`) entrega o papel do usuário. Sem login nenhuma tela abre, então isto entra na tarefa mesmo que o pedido seja outra tela.

8. `npm run build` passa. Faça um commit só do setup e do login antes da tela pedida.
