# Build from the frontend/ folder (the web app needs ../core):
#   docker build -f frontend/web/Dockerfile frontend
FROM node:22-alpine AS build
WORKDIR /src
COPY core ./core
COPY web/package.json web/package-lock.json ./web/
RUN cd web && npm ci
COPY web ./web
ENV NEXT_TELEMETRY_DISABLED=1
RUN cd web && npm run build

FROM node:22-alpine
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 PORT=3000 HOSTNAME=0.0.0.0
WORKDIR /app
# Standalone output keeps the folder layout under outputFileTracingRoot (frontend/)
COPY --from=build /src/web/.next/standalone ./
COPY --from=build /src/web/.next/static ./web/.next/static
USER node
EXPOSE 3000
CMD ["node", "web/server.js"]
