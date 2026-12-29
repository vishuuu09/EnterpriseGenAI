FROM node:22-alpine AS builder

WORKDIR /app

ARG VITE_API_URL=http://localhost:8000/api/v1
ENV VITE_API_URL=$VITE_API_URL

COPY package.json package-lock.json* ./
RUN npm install

COPY src ./src
COPY index.html ./
COPY vite.config.js ./

RUN npm run build

FROM node:22-alpine AS production

WORKDIR /app

COPY --from=builder /app/dist ./dist

# Use serve to serve the Vite dist directory
ENV NODE_ENV=production \
    PORT=3000

EXPOSE 3000

CMD ["npx", "serve", "-s", "dist", "-l", "3000"]
