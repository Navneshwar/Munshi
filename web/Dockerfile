FROM node:22-alpine AS build
WORKDIR /app
COPY package*.json ./
RUN npm install
COPY . .
RUN npm run build

FROM nginx:alpine
COPY default.conf.template /etc/nginx/templates/default.conf.template
# Default for docker compose; Render sets API_URL to the API service's URL.
ENV API_URL=http://api:8000 NGINX_ENVSUBST_FILTER=^API_URL$
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
