FROM node:26.14.0-alpine
WORKDIR /app
COPY package.json ./
COPY . .
EXPOSE 5173
CMD ["sh", "-c", "npm ci && npm run dev"]
