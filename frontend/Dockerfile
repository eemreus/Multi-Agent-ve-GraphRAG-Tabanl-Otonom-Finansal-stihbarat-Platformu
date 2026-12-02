# Aşama 1: derle (Node), aşama 2: statik dosyaları nginx ile sun.
FROM node:20-alpine AS derle
WORKDIR /uygulama
COPY package.json package-lock.json* ./
RUN npm install --no-audit --no-fund
COPY . .
# Tarayıcı API'ye bu adresten ulaşır (derleme sırasında koda gömülür).
ARG VITE_API_URL=http://localhost:8000
ENV VITE_API_URL=$VITE_API_URL
RUN npm run build

FROM nginx:1.27-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=derle /uygulama/dist /usr/share/nginx/html
EXPOSE 80
