# Витрина (Nuxt). Сборка: docker build -t lekala-frontend frontend
# Переменные NUXT_* читаются при запуске, пересобирать образ ради них не нужно.

FROM node:22-slim AS build
RUN corepack enable
WORKDIR /app

COPY package.json pnpm-lock.yaml ./
# postinstall (nuxt prepare) требует исходников — он отработает внутри nuxt build.
RUN pnpm install --frozen-lockfile --ignore-scripts

COPY . .
RUN pnpm build


FROM node:22-slim
WORKDIR /app
COPY --from=build /app/.output ./.output

ENV NODE_ENV=production \
    HOST=127.0.0.1 \
    PORT=3000

CMD ["node", ".output/server/index.mjs"]
