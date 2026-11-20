FROM node:26.13.1-alpine
WORKDIR /app
COPY package.json ./
COPY . .
EXPOSE 5173
CMD ["sh", "-c", "npm ci && npm run dev"]
